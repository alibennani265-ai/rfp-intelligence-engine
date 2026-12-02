"""Chargement d'un dossier de consultation complet (dossier local ou archive zip).

Chaque pièce est lue, classée (RC, CCTP, Q&R, avenant…), découpée en blocs dont
l'identifiant est unique dans le dossier, puis décrite dans un manifeste qui dit ce
qui a été lu, ce qui manque et pourquoi.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

from loguru import logger

from rfp_engine.ingestion.chunking import Chunk, chunk_pages
from rfp_engine.ingestion.doc_types import (
    DOC_TYPE_LABELS,
    DocType,
    classify,
    date_from_filename,
    is_candidate_form,
    precedence,
)
from rfp_engine.ingestion.loaders import SUPPORTED_SUFFIXES, load_document
from rfp_engine.ingestion.text_utils import fold_accents

IGNORED_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
MAX_ZIP_MEMBERS = 1000
MAX_ZIP_TOTAL_BYTES = 1_000_000_000  # 1 Go décompressé
MAX_ZIP_RATIO = 200  # au-delà : probable bombe de décompression
MAX_ZIP_DEPTH = 2  # zip contenant un zip contenant un zip : refusé


class UnsafeArchiveError(ValueError):
    """Archive refusée (taille, nombre de fichiers, taux de compression)."""


@dataclass
class DocumentRecord:
    doc_id: str
    filename: str
    relative_path: str
    doc_type: DocType
    type_label: str
    type_confidence: float
    precedence: int
    candidate_form: bool
    doc_date: date | None
    format: str
    pages: int
    chars: int
    chunks: int = 0
    ocr_pages: list[int] = field(default_factory=list)
    status: str = "ok"  # ok | partial | empty | unsupported | duplicate
    warnings: list[str] = field(default_factory=list)


@dataclass
class Dossier:
    dossier_id: str
    name: str
    documents: list[DocumentRecord]
    chunks: list[Chunk]
    warnings: list[str] = field(default_factory=list)

    def manifest(self) -> dict[str, Any]:
        """Description JSON du dossier (pièces, types, statut de lecture)."""
        docs = []
        for record in self.documents:
            item = asdict(record)
            item["doc_type"] = record.doc_type.value
            item["doc_date"] = record.doc_date.isoformat() if record.doc_date else None
            docs.append(item)
        by_status: dict[str, int] = {}
        for record in self.documents:
            by_status[record.status] = by_status.get(record.status, 0) + 1
        return {
            "dossier_id": self.dossier_id,
            "name": self.name,
            "n_documents": len(self.documents),
            "n_chunks": len(self.chunks),
            "by_status": by_status,
            "documents": docs,
            "warnings": self.warnings,
        }

    def index_records(self) -> list[dict[str, Any]]:
        """Blocs au format du moteur de recherche : texte affiché + texte indexé contextualisé."""
        return [
            {
                "id": chunk.chunk_id,
                "section": chunk.section,
                "text": chunk.text,
                "embed_text": contextual_text(chunk),
                "metadata": chunk.metadata,
            }
            for chunk in self.chunks
        ]


def contextual_text(chunk: Chunk) -> str:
    """Bloc précédé de sa pièce, page et section : un « 60 % » isolé redevient
    « Règlement de la consultation, article 5, 60 % » pour l'encodeur et le reranker."""
    meta = chunk.metadata
    header = " — ".join(
        part
        for part in (
            meta.get("type_label"),
            meta.get("source_file"),
            chunk.page_label,
            chunk.section,
        )
        if part
    )
    return f"[{header}]\n{chunk.text}"


def slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"\(\d+\)", "", fold_accents(text).lower())  # « fichier(1) » des téléchargements
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return slug[:max_len].strip("-") or "piece"


# ------------------------------------------------------------------ archives zip


def _member_name(info: zipfile.ZipInfo) -> str:
    """Nom lisible : les zips Windows sans drapeau UTF-8 sont souvent en UTF-8 réel."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _is_ignored(parts: tuple[str, ...]) -> bool:
    return any(
        part.startswith((".", "~$")) or part == "__MACOSX" or part in IGNORED_NAMES
        for part in parts
    )


def safe_extract_zip(zip_path: Path, dest: Path, depth: int = 1) -> list[str]:
    """Extrait une archive sans permettre d'écrire hors de `dest` (« zip slip ») et en
    refusant les archives démesurées. Les zips imbriqués sont extraits dans un sous-dossier.
    Renvoie les avertissements (membres ignorés)."""
    if depth > MAX_ZIP_DEPTH:
        raise UnsafeArchiveError(f"Archives imbriquées trop profondes : {zip_path.name}")
    warnings: list[str] = []
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) > MAX_ZIP_MEMBERS:
            raise UnsafeArchiveError(f"{len(members)} fichiers dans {zip_path.name}")
        total = sum(m.file_size for m in members)
        compressed = sum(m.compress_size for m in members) or 1
        if total > MAX_ZIP_TOTAL_BYTES or total / compressed > MAX_ZIP_RATIO:
            raise UnsafeArchiveError(f"Taille décompressée suspecte : {zip_path.name}")
        for member in members:
            name = _member_name(member)
            parts = PurePosixPath(name.replace("\\", "/")).parts
            target = dest.joinpath(*parts).resolve()
            if name.startswith(("/", "\\")) or ".." in parts or not target.is_relative_to(dest):
                warnings.append(f"Chemin refusé dans l'archive : {name}")
                continue
            if _is_ignored(parts):
                continue
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                warnings.append(f"Lien symbolique ignoré : {name}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, target.open("wb") as out:
                out.write(src.read())
            if target.suffix.lower() == ".zip":
                inner = target.with_suffix("")
                warnings += safe_extract_zip(target, inner, depth + 1)
                target.unlink()
    return warnings


# ---------------------------------------------------------------------- dossier


def _iter_files(root: Path) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and not _is_ignored(p.relative_to(root).parts)
    )


def _status(fmt_supported: bool, pages: int, missing_pages: int) -> str:
    if not fmt_supported:
        return "unsupported"
    if pages == 0:
        return "empty"
    return "partial" if missing_pages else "ok"


def _duplicate_record(path: Path, relative: str, original: str) -> DocumentRecord:
    classification = classify(path.name)
    return DocumentRecord(
        doc_id="",
        filename=path.name,
        relative_path=relative,
        doc_type=classification.doc_type,
        type_label=DOC_TYPE_LABELS[classification.doc_type],
        type_confidence=classification.confidence,
        precedence=precedence(classification.doc_type),
        candidate_form=is_candidate_form(classification.doc_type),
        doc_date=date_from_filename(path.name),
        format=path.suffix.lower().lstrip("."),
        pages=0,
        chars=0,
        status="duplicate",
        warnings=[f"Doublon de {original}"],
    )


def _load_folder(root: Path, dossier_id: str, name: str, ocr: bool) -> Dossier:
    records: list[DocumentRecord] = []
    chunks: list[Chunk] = []
    used_ids: set[str] = set()
    seen_digests: dict[str, str] = {}
    for path in _iter_files(root):
        relative = path.relative_to(root).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen_digests:  # même pièce déposée deux fois : indexée une seule fois
            records.append(_duplicate_record(path, relative, seen_digests[digest]))
            continue
        seen_digests[digest] = relative
        loaded = load_document(path, ocr=ocr)
        head = loaded.pages[0].text if loaded.pages else ""
        classification = classify(path.name, head)

        doc_id = slugify(path.stem)
        while doc_id in used_ids:
            doc_id = f"{doc_id}-{len(used_ids)}"
        used_ids.add(doc_id)

        record = DocumentRecord(
            doc_id=doc_id,
            filename=path.name,
            relative_path=relative,
            doc_type=classification.doc_type,
            type_label=DOC_TYPE_LABELS[classification.doc_type],
            type_confidence=classification.confidence,
            precedence=precedence(classification.doc_type),
            candidate_form=is_candidate_form(classification.doc_type),
            doc_date=date_from_filename(path.name),
            format=loaded.format,
            pages=len(loaded.pages),
            chars=loaded.chars,
            ocr_pages=loaded.ocr_pages,
            status=_status(
                path.suffix.lower() in SUPPORTED_SUFFIXES,
                len(loaded.pages),
                len(loaded.pages_without_text),
            ),
            warnings=loaded.warnings,
        )
        doc_chunks = chunk_pages(loaded.pages, id_prefix=f"{dossier_id}/{doc_id}")
        for chunk in doc_chunks:
            chunk.metadata.update(
                {
                    "dossier_id": dossier_id,
                    "doc_id": doc_id,
                    "source_file": path.name,
                    "doc_type": record.doc_type.value,
                    "type_label": record.type_label,
                    "precedence": record.precedence,
                    "candidate_form": record.candidate_form,
                    "doc_date": record.doc_date.isoformat() if record.doc_date else None,
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                }
            )
        record.chunks = len(doc_chunks)
        records.append(record)
        chunks.extend(doc_chunks)
        logger.info(
            f"{path.name} → {record.doc_type.value} ({record.status}, {record.chunks} blocs)"
        )
    return Dossier(dossier_id=dossier_id, name=name, documents=records, chunks=chunks)


def load_dossier(
    source: str | Path,
    *,
    name: str | None = None,
    dossier_id: str | None = None,
    ocr: bool = True,
) -> Dossier:
    """Charge un dossier (répertoire, zip, ou répertoire contenant des zips)."""
    source = Path(source)
    if not source.exists():
        raise FileNotFoundError(source)
    name = name or source.stem
    dossier_id = dossier_id or slugify(name, max_len=40)

    with tempfile.TemporaryDirectory(prefix="dossier-") as tmp:
        workdir = Path(tmp)
        warnings: list[str] = []
        if source.is_file():
            if source.suffix.lower() != ".zip":
                raise ValueError(f"Un dossier ou une archive .zip est attendu : {source.name}")
            warnings += safe_extract_zip(source, workdir)
            root = workdir
        else:
            zips = [p for p in _iter_files(source) if p.suffix.lower() == ".zip"]
            if zips:  # copie de travail : les zips sont dépliés sans toucher à l'original
                for path in _iter_files(source):
                    target = workdir / path.relative_to(source)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if path.suffix.lower() == ".zip":
                        warnings += safe_extract_zip(path, target.with_suffix(""))
                    else:
                        target.write_bytes(path.read_bytes())
                root = workdir
            else:
                root = source
        dossier = _load_folder(root, dossier_id, name, ocr)
    dossier.warnings = warnings + dossier.warnings
    return dossier
