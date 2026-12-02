import zipfile

import pytest
from docx import Document

from rfp_engine.ingestion.dossier import (
    UnsafeArchiveError,
    load_dossier,
    safe_extract_zip,
    slugify,
)

RC = "ARTICLE 5 - CRITERES\nValeur technique 80 %, prix 20 %. Date limite : 7 decembre 2026 a 12 h."
QR = "Question 3 : quelle ponderation pour le lot 2 ?\nReponse : valeur technique 60 %, prix 40 %."


@pytest.fixture
def dossier_dir(tmp_path, make_pdf):
    root = tmp_path / "AO MMI"
    root.mkdir()
    (root / "rc.pdf").write_bytes(make_pdf("rc.pdf", [RC]).read_bytes())
    (root / "Liste_QR_181126.pdf").write_bytes(make_pdf("qr.pdf", [QR]).read_bytes())
    word = Document()
    word.add_paragraph("Décomposition du prix global et forfaitaire")
    word.add_paragraph("Tranche ferme : à compléter par le candidat")
    word.save(root / "DPGF.docx")
    (root / ".DS_Store").write_bytes(b"\x00")
    (root / "~$DPGF.docx").write_bytes(b"\x00")
    return root


def test_folder_is_loaded_classified_and_chunked(dossier_dir):
    dossier = load_dossier(dossier_dir, ocr=False)
    types = {d.filename: d.doc_type.value for d in dossier.documents}
    assert types == {"rc.pdf": "rc", "Liste_QR_181126.pdf": "qa", "DPGF.docx": "price_form"}
    assert dossier.dossier_id == "ao-mmi"
    ids = [c.chunk_id for c in dossier.chunks]
    assert len(ids) == len(set(ids)) and ids[0].startswith("ao-mmi/")

    qa = next(d for d in dossier.documents if d.doc_type.value == "qa")
    assert qa.doc_date.isoformat() == "2026-11-18" and qa.precedence > 4 - 1
    assert next(d for d in dossier.documents if d.filename == "DPGF.docx").candidate_form


def test_index_records_carry_context_and_metadata(dossier_dir):
    records = load_dossier(dossier_dir, ocr=False).index_records()
    rc = next(r for r in records if r["metadata"]["doc_type"] == "rc")
    assert rc["embed_text"].startswith("[Règlement de la consultation (RC) — rc.pdf — p. 1")
    assert rc["text"] in rc["embed_text"]
    assert rc["metadata"]["page_start"] == 1 and rc["metadata"]["dossier_id"] == "ao-mmi"


def test_manifest_reports_unsupported_and_empty_pieces(dossier_dir, make_pdf):
    (dossier_dir / "plan.dwg").write_bytes(b"\x00\x01")
    make_pdf("blank.pdf", [""]).replace(dossier_dir / "scan.pdf")
    manifest = load_dossier(dossier_dir, ocr=False).manifest()
    status = {d["filename"]: d["status"] for d in manifest["documents"]}
    assert status["plan.dwg"] == "unsupported" and status["scan.pdf"] == "empty"
    assert manifest["by_status"]["ok"] == 3


def test_zip_with_nested_zip_is_loaded(dossier_dir, tmp_path):
    inner = tmp_path / "annexes.zip"
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("Annexe_programme.txt", "Programme muséographique : trois balades.")
    outer = tmp_path / "DCE.zip"
    with zipfile.ZipFile(outer, "w") as z:
        for f in dossier_dir.iterdir():
            z.write(f, f"DCE/{f.name}")
        z.write(inner, "DCE/annexes.zip")
        z.writestr("__MACOSX/DCE/._rc.pdf", "junk")
    dossier = load_dossier(outer, ocr=False)
    names = sorted(d.relative_path for d in dossier.documents)
    assert "DCE/annexes/Annexe_programme.txt" in names
    assert not any("MACOSX" in n or n.endswith(".DS_Store") for n in names)


def test_zip_slip_member_is_refused(tmp_path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../../outside.txt", "pwned")
        z.writestr("ok.txt", "contenu")
    dest = tmp_path / "out"
    warnings = safe_extract_zip(archive, dest)
    assert (dest / "ok.txt").exists()
    assert not (tmp_path / "outside.txt").exists() and not (tmp_path.parent / "outside.txt").exists()
    assert warnings and "refusé" in warnings[0]


def test_zip_bomb_is_refused(tmp_path):
    archive = tmp_path / "bomb.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("zeros.txt", b"\x00" * 50_000_000)
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")


def test_identical_files_are_indexed_once(dossier_dir):
    sub = dossier_dir / "02_A_remplir"
    sub.mkdir()
    (sub / "DPGF.docx").write_bytes((dossier_dir / "DPGF.docx").read_bytes())
    dossier = load_dossier(dossier_dir, ocr=False)
    duplicate = next(d for d in dossier.documents if d.status == "duplicate")
    assert duplicate.relative_path == "DPGF.docx" or duplicate.relative_path == "02_A_remplir/DPGF.docx"
    assert duplicate.chunks == 0 and "Doublon" in duplicate.warnings[0]
    assert sum(1 for c in dossier.chunks if c.metadata["source_file"] == "DPGF.docx") > 0


def test_slugify():
    assert slugify("Modèle_Déclaration_sur_honneur(1)") == "modele-declaration-sur-honneur"
    assert slugify("???") == "piece"
