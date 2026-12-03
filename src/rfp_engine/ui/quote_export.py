"""Export de la proposition de chiffrage au format du devis N7 : Word (.docx) et Markdown.

Les deux exports suivent le plan du devis N7 : contexte, délai, remarques, détail des phases
et des items, total, récapitulatif par milestone et calendrier prévisionnel.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from rfp_engine.domain import n7

NAVY = RGBColor(0x1E, 0x2B, 0x4D)
MUTED = RGBColor(0x6B, 0x7A, 0x99)
NAVY_FILL, GOLD_FILL, EMPTY_FILL = "1E2B4D", "EEB443", "EEF1F6"
TITLE = "N7 Consulting - Proposition de chiffrage"
RECAP_HEADERS = ("JEH", "Prestation HT", "Frais de structure (5 %)", "Montant total HT", "TVA 20 %", "Total TTC")


def euros(value: float, cents: bool = False) -> str:
    text = f"{value:,.2f}" if cents else f"{value:,.0f}"
    return text.replace(",", " ").replace(".", ",") + " €"


def _recap_cells(row: dict[str, Any]) -> list[str]:
    return [str(row["jeh"]), *(euros(row[k], cents=True) for k in
                               ("prestation_ht", "structure_fee_ht", "total_ht", "vat", "total_ttc"))]


def _totals(quote: dict[str, Any]) -> list[tuple[str, str]]:
    lines = []
    if len(quote["milestones"]) > 1:
        split = " · ".join(f"milestone {i} : {m['jeh']} JEH" for i, m in enumerate(quote["milestones"], start=1))
        lines.append(("Répartition", split))
    return [
        *lines,
        ("Nombre de JEH", str(quote["jeh"])),
        ("Prix d'un JEH", euros(quote["jeh_price_ht"], cents=True)),
        ("Prestation", f"{euros(quote['prestation_ht'], cents=True)} HT"),
        ("Frais de structure (5 % de la prestation, obligatoires)", f"{euros(quote['structure_fee_ht'], cents=True)} HT"),
        ("Montant total", f"{euros(quote['total_ht'], cents=True)} HT"),
        ("TVA 20 % (à titre indicatif) sur les encaissements",
         f"{euros(quote['vat'], cents=True)}, soit {euros(quote['total_ttc'], cents=True)} TTC"),
        ("Durée (à titre indicatif)", f"{quote['weeks']} semaines"),
        ("Type de livrable", quote["deliverables"]),
    ]


# ------------------------------------------------------------------ Markdown


def to_markdown(quote: dict[str, Any]) -> str:
    lines = [f"# {TITLE}", "", f"Devis technique - Valable jusqu'au {quote['valid_until']}", "",
             "## Contexte et objectif de l'étude", "", quote["context"], "", "## Délai", "", quote["deadline_text"], "",
             "## Remarques sur le chiffrage", "", *[f"{r}\n" for r in quote["remarks"]],
             "## Détail des phases du bon de commande", "", f"### Bon de commande : {quote['title']}", "",
             f"_{quote['summary']} - {quote['weeks']} semaines_", "", quote["schedule_text"], ""]
    several = len(quote["milestones"]) > 1
    for i, milestone in enumerate(quote["milestones"], start=1):
        if several:
            lines += [f"### Milestone {i} : {milestone['title']}", ""]
        for phase in milestone["phases"]:
            lines += [f"#### Phase {phase['number']} : {phase['title']}", ""]
            for item in phase["items"]:
                lines += [f"**{item['heading']}**", "", *[f"- {p}" for p in item["points"]], ""]
        if several:
            lines += [f"**Sous-total milestone {i} : {milestone['jeh']} JEH**", ""]
    follow_up = ("Suivi personnalisé de votre projet par un chargé d'affaires. Processus de sélection de "
                 "l'intervenant qui réalisera l'étude.")
    lines += ["### Suivi de projet et sélection : offert", "", follow_up, "", "### Total bon de commande", ""]
    lines += [f"- {label} : {value}" for label, value in _totals(quote)]
    lines += ["", "## Récapitulatif du bon de commande", "", "| | " + " | ".join(RECAP_HEADERS) + " |",
              "|---|" + "---:|" * len(RECAP_HEADERS)]
    lines += [f"| {row['label']} | " + " | ".join(_recap_cells(row)) + " |" for row in quote["recap"]]
    weeks = range(1, quote["weeks"] + 1)
    lines += ["", "## Calendrier prévisionnel", "", "| Semaines | " + " | ".join(str(w) for w in weeks) + " |",
              "|---|" + ":-:|" * len(weeks)]
    lines += [f"| {row['label']} | " + " | ".join("■" if w in row["weeks"] else "" for w in weeks) + " |"
              for row in quote["calendar"]]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ Word


def _shade(cell: Any, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def _field(run: Any, code: str) -> None:
    """Champ Word (numéro de page) inséré dans un run."""
    for kind, text in (("begin", None), (None, code), ("end", None)):
        if kind:
            element = OxmlElement("w:fldChar")
            element.set(qn("w:fldCharType"), kind)
        else:
            element = OxmlElement("w:instrText")
            element.set(qn("xml:space"), "preserve")
            element.text = text
        run._r.append(element)


def _text(paragraph: Any, text: str, *, bold: bool = False, italic: bool = False, size: float | None = None,
          color: RGBColor | None = None) -> Any:
    run = paragraph.add_run(text)
    run.bold, run.italic = bold, italic
    if size:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    return run


def _heading(doc: Any, text: str, size: float = 13, space_before: float = 12) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(space_before)
    paragraph.paragraph_format.keep_with_next = True
    _text(paragraph, text, bold=True, size=size, color=NAVY)


def _footer(section: Any) -> None:
    footer = section.footer
    for i, line in enumerate(n7.LEGAL_FOOTER):
        paragraph = footer.paragraphs[0] if i == 0 else footer.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(0)
        _text(paragraph, line, size=7, color=MUTED)
    page = footer.add_paragraph()
    page.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = _text(page, "", size=8, color=MUTED)
    _field(run, "PAGE")
    run = _text(page, "/", size=8, color=MUTED)
    _field(run, "NUMPAGES")


def _fix_widths(table: Any, widths: list[float]) -> None:
    """Largeurs de colonnes respectées par Word et LibreOffice (grille du tableau et cellules)."""
    table.autofit = False
    for column, width in zip(table.columns, widths, strict=True):
        column.width = Cm(width)
        for cell in column.cells:
            cell.width = Cm(width)


def _table(doc: Any, header: list[str], rows: list[list[str]], widths: list[float], size: float = 8.5) -> Any:
    table = doc.add_table(rows=1 + len(rows), cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _fix_widths(table, widths)
    for r, values in enumerate([header, *rows]):
        for c, value in enumerate(values):
            cell = table.cell(r, c)
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if c == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            last = r == len(rows)
            _text(paragraph, value, bold=r == 0 or last, size=size, color=NAVY if r == 0 else None)
            if r == 0:
                _shade(cell, EMPTY_FILL)
    return table


def _calendar(doc: Any, quote: dict[str, Any]) -> None:
    weeks = quote["weeks"]
    label_width = 6.0
    week_width = max(0.35, (17.0 - label_width) / weeks)
    table = doc.add_table(rows=1 + len(quote["calendar"]), cols=1 + weeks)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _fix_widths(table, [label_width] + [week_width] * weeks)
    header = table.rows[0].cells
    _text(header[0].paragraphs[0], "Semaines", bold=True, size=7, color=NAVY)
    for w in range(1, weeks + 1):
        header[w].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        _text(header[w].paragraphs[0], str(w), size=6.5, color=MUTED)
    for r, row in enumerate(quote["calendar"], start=1):
        cells = table.rows[r].cells
        _text(cells[0].paragraphs[0], row["label"], bold=row["kind"] == "milestone", size=7)
        for w in range(1, weeks + 1):
            active = w in row["weeks"]
            _shade(cells[w], (GOLD_FILL if row["kind"] == "milestone" else NAVY_FILL) if active else EMPTY_FILL)


def to_docx(quote: dict[str, Any]) -> bytes:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    for side in ("left_margin", "right_margin"):
        setattr(section, side, Cm(2))
    section.top_margin, section.bottom_margin = Cm(1.8), Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(10)
    normal.paragraph_format.space_after = Pt(4)
    _footer(section)

    _text(doc.add_paragraph(), TITLE, bold=True, size=20, color=NAVY)
    _text(doc.add_paragraph(), f"Devis technique - Valable jusqu'au {quote['valid_until']}", size=10, color=MUTED)
    _heading(doc, "Contexte et objectif de l'étude")
    doc.add_paragraph(quote["context"])
    _heading(doc, "Délai")
    doc.add_paragraph(quote["deadline_text"])
    _heading(doc, "Remarques sur le chiffrage")
    for remark in quote["remarks"]:
        doc.add_paragraph(remark)

    _heading(doc, "Détail des phases du bon de commande", size=15, space_before=18)
    _heading(doc, f"Bon de commande : {quote['title']}", size=12, space_before=4)
    _text(doc.add_paragraph(), f"{quote['summary']} - {quote['weeks']} semaines", italic=True)
    _text(doc.add_paragraph(), quote["schedule_text"], size=9, color=MUTED)
    several = len(quote["milestones"]) > 1
    for i, milestone in enumerate(quote["milestones"], start=1):
        if several:
            _heading(doc, f"Milestone {i} : {milestone['title']}", size=12)
        for phase in milestone["phases"]:
            _heading(doc, f"Phase {phase['number']} : {phase['title']}", size=11, space_before=8)
            for item in phase["items"]:
                paragraph = doc.add_paragraph()
                paragraph.paragraph_format.keep_with_next = bool(item["points"])
                _text(paragraph, item["heading"], bold=True)
                for point in item["points"]:
                    doc.add_paragraph(point, style="List Bullet")
        if several:
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            _text(paragraph, f"Sous-total milestone {i} : {milestone['jeh']} JEH", bold=True, color=NAVY)

    _heading(doc, "Suivi de projet et sélection : offert", size=11)
    doc.add_paragraph("Suivi personnalisé de votre projet par un chargé d'affaires.")
    doc.add_paragraph("Processus de sélection de l'intervenant qui réalisera l'étude.")
    _heading(doc, "Total bon de commande", size=12)
    for label, value in _totals(quote):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(1)
        _text(paragraph, f"{label} : ", bold=True)
        _text(paragraph, value)

    doc.add_page_break()
    _heading(doc, "Récapitulatif du bon de commande", space_before=0)
    _table(doc, ["", *RECAP_HEADERS], [[row["label"], *_recap_cells(row)] for row in quote["recap"]],
           [5.0, 1.2, 2.2, 2.4, 2.4, 1.9, 2.0])
    _text(doc.add_paragraph(), f"Montants en euros. Prix d'un JEH : {euros(quote['jeh_price_ht'], cents=True)} HT. "
          "TVA à titre indicatif sur les encaissements.", size=8, color=MUTED)
    _heading(doc, "Calendrier prévisionnel")
    _calendar(doc, quote)
    _text(doc.add_paragraph(), quote["schedule_text"], size=8, color=MUTED)

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
