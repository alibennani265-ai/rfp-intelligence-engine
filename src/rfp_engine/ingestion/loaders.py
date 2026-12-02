"""Lecture d'une pièce de dossier en pages de texte, quel que soit son format.

Formats : PDF (texte natif, OCR Tesseract des pages scannées si l'outil est installé),
DOCX (paragraphes et tableaux dans l'ordre du document), XLSX (une page par feuille),
DOC (Word 97 via textutil, antiword ou LibreOffice), TXT et Markdown.

Un lecteur ne lève pas d'exception pour un fichier illisible : il renvoie un document
vide accompagné d'avertissements, pour que le manifeste du dossier dise ce qui manque.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger

from rfp_engine.ingestion.text_utils import is_toc_line, strip_repeated_edges

SUPPORTED_SUFFIXES = frozenset({".pdf", ".docx", ".doc", ".xlsx", ".xlsm", ".txt", ".md"})
MIN_PAGE_CHARS = 40  # en dessous, la page est considérée comme scannée (sans couche texte)
EXTERNAL_TIMEOUT_S = 120


@dataclass(frozen=True)
class Page:
    number: int  # numéro de page (PDF) ou de feuille (XLSX), 1 pour un texte continu
    text: str
    label: str | None = None  # nom de feuille Excel


@dataclass
class LoadedDocument:
    path: Path
    format: str
    pages: list[Page] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ocr_pages: list[int] = field(default_factory=list)
    pages_without_text: list[int] = field(default_factory=list)

    @property
    def chars(self) -> int:
        return sum(len(p.text) for p in self.pages)


def _clean_lines(text: str) -> list[str]:
    return [
        re.sub(r"[ \t]+", " ", ln).strip()
        for ln in text.splitlines()
        if ln.strip() and not is_toc_line(ln)
    ]


# --------------------------------------------------------------------------- PDF


def ocr_available() -> bool:
    return bool(shutil.which("tesseract") and shutil.which("pdftoppm"))


def _ocr_pdf_page(path: Path, page_number: int, lang: str = "fra") -> str:
    """OCR d'une page via pdftoppm (rendu 300 dpi) + tesseract, sans dépendance Python."""
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        subprocess.run(
            ["pdftoppm", "-r", "300", "-f", str(page_number), "-l", str(page_number),
             "-png", "-singlefile", str(path), str(prefix)],
            check=True, capture_output=True, timeout=EXTERNAL_TIMEOUT_S,
        )
        result = subprocess.run(
            ["tesseract", f"{prefix}.png", "-", "-l", lang],
            check=True, capture_output=True, text=True, timeout=EXTERNAL_TIMEOUT_S,
        )
    return result.stdout


def load_pdf(path: Path, *, ocr: bool = True, ocr_lang: str = "fra") -> LoadedDocument:
    from pypdf import PdfReader

    doc = LoadedDocument(path=path, format="pdf")
    try:
        reader = PdfReader(path)
        raw_pages: list[str] = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if len(text.strip()) < MIN_PAGE_CHARS:
                try:  # certains PDF ne livrent leur texte qu'en mode « layout »
                    text = page.extract_text(extraction_mode="layout") or text
                except Exception as exc:  # noqa: BLE001
                    logger.debug(f"{path.name} : extraction « layout » impossible ({exc})")
            raw_pages.append(text)
    except Exception as exc:  # noqa: BLE001 - PDF corrompu ou chiffré
        doc.warnings.append(f"PDF illisible : {exc}")
        return doc

    can_ocr = ocr and ocr_available()
    pages_lines: list[list[str]] = []
    for number, text in enumerate(raw_pages, start=1):
        if len(text.strip()) < MIN_PAGE_CHARS:
            if can_ocr:
                try:
                    text = _ocr_pdf_page(path, number, ocr_lang)
                    doc.ocr_pages.append(number)
                except (subprocess.SubprocessError, OSError) as exc:
                    doc.warnings.append(f"OCR échoué page {number} : {exc}")
            if len(text.strip()) < MIN_PAGE_CHARS:
                doc.pages_without_text.append(number)
        pages_lines.append(_clean_lines(text))

    for number, lines in enumerate(strip_repeated_edges(pages_lines), start=1):
        page_text = "\n".join(lines).strip()
        if page_text:
            doc.pages.append(Page(number=number, text=page_text))

    if doc.pages_without_text:
        if can_ocr:
            hint = ""
        elif not ocr:
            hint = " (OCR désactivé)"
        else:
            hint = " (installez tesseract et poppler pour l'OCR)"
        doc.warnings.append(f"{len(doc.pages_without_text)} page(s) sans texte{hint}")
    return doc


# -------------------------------------------------------------------------- DOCX


def load_docx(path: Path) -> LoadedDocument:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = LoadedDocument(path=path, format="docx")
    try:
        word = Document(str(path))
    except Exception as exc:  # noqa: BLE001
        doc.warnings.append(f"DOCX illisible : {exc}")
        return doc

    lines: list[str] = []
    for block in word.element.body.iterchildren():
        tag = block.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(block, word).text.strip()
            if text:
                lines.append(text)
        elif tag == "tbl":
            for row in Table(block, word).rows:
                cells: list[str] = []
                for cell in row.cells:  # les cellules fusionnées sont répétées
                    value = cell.text.strip()
                    if value and (not cells or cells[-1] != value):
                        cells.append(value)
                if cells:
                    lines.append(" | ".join(cells))
    text = "\n".join(ln for ln in lines if not is_toc_line(ln))
    if text:
        doc.pages.append(Page(number=1, text=text))
    else:
        doc.warnings.append("DOCX sans texte")
    return doc


# -------------------------------------------------------------------------- XLSX


def _format_cell(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_xlsx(path: Path) -> LoadedDocument:
    from openpyxl import load_workbook

    doc = LoadedDocument(path=path, format="xlsx")
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        doc.warnings.append(f"XLSX illisible : {exc}")
        return doc
    try:
        for number, sheet in enumerate(workbook.worksheets, start=1):
            rows: list[str] = []
            for row in sheet.iter_rows(values_only=True):
                cells = [_format_cell(v) for v in row if v is not None and str(v).strip()]
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                doc.pages.append(Page(number=number, text="\n".join(rows), label=sheet.title))
    finally:
        workbook.close()
    if not doc.pages:
        doc.warnings.append("Classeur vide")
    return doc


# ----------------------------------------------------------------------- DOC (97)


def _doc_converters(path: Path, outdir: Path) -> list[tuple[str, list[str], Path | None]]:
    """(outil, commande, fichier produit ou None si la sortie standard porte le texte)."""
    return [
        ("textutil", ["textutil", "-convert", "txt", "-stdout", str(path)], None),
        ("antiword", ["antiword", "-w", "0", str(path)], None),
        ("soffice", ["soffice", "--headless", "--convert-to", "txt:Text", "--outdir",
                     str(outdir), str(path)], outdir / f"{path.stem}.txt"),
    ]


def load_doc(path: Path) -> LoadedDocument:
    doc = LoadedDocument(path=path, format="doc")
    with tempfile.TemporaryDirectory() as tmp:
        for tool, cmd, produced in _doc_converters(path, Path(tmp)):
            if not shutil.which(tool):
                continue
            try:
                result = subprocess.run(
                    cmd, check=True, capture_output=True, text=True, timeout=EXTERNAL_TIMEOUT_S
                )
                text = produced.read_text(errors="replace") if produced else result.stdout
            except (subprocess.SubprocessError, OSError) as exc:
                doc.warnings.append(f"{tool} a échoué : {exc}")
                continue
            lines = _clean_lines(text)
            if lines:
                doc.pages.append(Page(number=1, text="\n".join(lines)))
                return doc
    doc.warnings.append(
        "Format .doc non lu : installez LibreOffice ou antiword, ou convertissez en .docx"
    )
    return doc


# ------------------------------------------------------------------------- texte


def load_text(path: Path) -> LoadedDocument:
    doc = LoadedDocument(path=path, format=path.suffix.lower().lstrip("."))
    text = "\n".join(_clean_lines(path.read_text(encoding="utf-8", errors="replace")))
    if text:
        doc.pages.append(Page(number=1, text=text))
    return doc


def load_document(path: str | Path, *, ocr: bool = True) -> LoadedDocument:
    """Lit une pièce selon son extension ; formats inconnus : document vide + avertissement."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        doc = load_pdf(path, ocr=ocr)
    elif suffix == ".docx":
        doc = load_docx(path)
    elif suffix in {".xlsx", ".xlsm"}:
        doc = load_xlsx(path)
    elif suffix == ".doc":
        doc = load_doc(path)
    elif suffix in {".txt", ".md"}:
        doc = load_text(path)
    else:
        doc = LoadedDocument(path=path, format=suffix.lstrip(".") or "inconnu")
        doc.warnings.append(f"Format non pris en charge : {suffix or 'sans extension'}")
    for warning in doc.warnings:
        logger.warning(f"{path.name} : {warning}")
    return doc
