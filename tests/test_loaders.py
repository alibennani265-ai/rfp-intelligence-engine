import shutil
import subprocess

import pytest
from docx import Document
from openpyxl import Workbook

from rfp_engine.ingestion.loaders import load_document

PAGE = "ARTICLE 5 - CRITERES DE JUGEMENT\nLa valeur technique compte pour 60 % de la note."


def test_pdf_pages_keep_their_number(make_pdf):
    path = make_pdf("rc.pdf", [PAGE, "Delai de validite des offres : 180 jours a compter de la remise."])
    doc = load_document(path, ocr=False)
    assert doc.format == "pdf"
    assert [p.number for p in doc.pages] == [1, 2]
    assert "180 jours" in doc.pages[1].text


def test_blank_pdf_page_is_reported_without_ocr(make_pdf):
    path = make_pdf("scan.pdf", [PAGE, ""])
    doc = load_document(path, ocr=False)
    assert doc.pages_without_text == [2]
    assert any("sans texte" in w for w in doc.warnings)


def test_repeated_footer_is_removed(make_pdf):
    footer = "Marche ENV2026-05 - Reglement de la consultation"
    pages = [f"Contenu specifique numero {i} assez long pour compter.\n{footer}" for i in range(4)]
    doc = load_document(make_pdf("rc.pdf", pages), ocr=False)
    assert all(footer not in p.text for p in doc.pages)


def test_docx_reads_paragraphs_and_tables_in_order(tmp_path):
    word = Document()
    word.add_paragraph("Cadre de réponse")
    table = word.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Pièce", "Obligatoire"
    table.cell(1, 0).text, table.cell(1, 1).text = "DC1", "Oui"
    word.add_paragraph("Fin du cadre")
    word.save(tmp_path / "cadre.docx")

    doc = load_document(tmp_path / "cadre.docx")
    assert doc.pages[0].text.splitlines() == [
        "Cadre de réponse",
        "Pièce | Obligatoire",
        "DC1 | Oui",
        "Fin du cadre",
    ]


def test_xlsx_gives_one_page_per_sheet(tmp_path):
    book = Workbook()
    book.active.title = "Suivi"
    book.active.append(["Pièce", "Statut"])
    book.active.append(["Note technique", "À faire"])
    prix = book.create_sheet("Prix")
    prix.append(["Total HT", 12500.0])
    book.save(tmp_path / "suivi.xlsx")

    doc = load_document(tmp_path / "suivi.xlsx")
    assert [(p.number, p.label) for p in doc.pages] == [(1, "Suivi"), (2, "Prix")]
    assert doc.pages[1].text == "Total HT | 12500"


def test_text_and_unsupported_formats(tmp_path):
    (tmp_path / "notes.md").write_text("# Titre\n\nDate limite : 15/12 à 14 h", encoding="utf-8")
    (tmp_path / "plan.dwg").write_bytes(b"\x00\x01")
    assert "15/12" in load_document(tmp_path / "notes.md").pages[0].text
    unsupported = load_document(tmp_path / "plan.dwg")
    assert not unsupported.pages
    assert "non pris en charge" in unsupported.warnings[0]


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice absent")
def test_legacy_doc_is_converted(tmp_path):
    word = Document()
    word.add_paragraph("Formulaire DC1 - lettre de candidature")
    word.save(tmp_path / "dc1.docx")
    subprocess.run(
        ["soffice", "--headless", "--convert-to", "doc", "--outdir", str(tmp_path),
         str(tmp_path / "dc1.docx")],
        check=True, capture_output=True, timeout=120,
    )
    doc = load_document(tmp_path / "dc1.doc")
    assert "lettre de candidature" in doc.pages[0].text
