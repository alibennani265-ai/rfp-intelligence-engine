import json
from datetime import date
from io import BytesIO

from docx import Document

from rfp_engine.analysis.quote import build_quote
from rfp_engine.ui.quote_export import euros, to_docx, to_markdown
from tests.test_quote import FACTS, PRICING, PUBLIC, retrieve

REPLY = {
    "intitule": "Étude hydraulique du bassin", "resume": "Modélisation, calage",
    "contexte": "Le Parc veut comprendre le ruissellement.",
    "milestones": [{"titre": "Tranche ferme", "phases": [{"titre": "Modélisation", "items": [
        {"tache": 1, "titre": "Modèle", "points": ["Maillage du bassin", "Pluies de projet", "Modèle livré"]},
        {"tache": 2, "titre": "Calage", "points": ["Crue de référence"]}]}]},
        {"titre": "Tranche optionnelle", "phases": [{"titre": "Valorisation", "items": [
            {"tache": 3, "titre": "Tableau de bord", "points": ["Indicateurs"]}]}]}],
    "livrables": "Rapport et modèle.",
}


def quote_dict():
    quote = build_quote(pricing=PRICING, facts=FACTS, manifest=PUBLIC, retrieve=retrieve,
                        llm=lambda m: json.dumps(REPLY), today=date(2026, 12, 3))
    return json.loads(json.dumps(quote.to_dict()))  # tel que stocké dans le rapport


def test_amounts_are_written_the_french_way():
    assert euros(8925, cents=True) == "8 925,00 €" and euros(500) == "500 €"


def test_word_quote_follows_the_n7_layout():
    quote = quote_dict()
    doc = Document(BytesIO(to_docx(quote)))
    text = "\n".join(p.text for p in doc.paragraphs)
    for expected in ("N7 Consulting - Proposition de chiffrage", "Contexte et objectif de l'étude", "Délai",
                     "Remarques sur le chiffrage", "Bon de commande : Étude hydraulique du bassin",
                     "Milestone 2 : Tranche optionnelle", "Item 1.1 (SP1) : Cadrage", "Sous-total milestone 1",
                     "Frais de structure (5 % de la prestation, obligatoires) : 225,00 € HT",
                     "Montant total : 4 725,00 € HT", "Calendrier prévisionnel"):
        assert expected in text, expected
    assert "Maillage du bassin" in [p.text for p in doc.paragraphs if p.style.name == "List Bullet"]
    footer = "\n".join(p.text for p in doc.sections[0].footer.paragraphs)
    assert "SIRET" in footer and "Junior-Entreprise" in footer
    recap, calendar = doc.tables
    assert recap.rows[-1].cells[0].text == "Total bon de commande" and recap.rows[-1].cells[1].text == "9"
    assert len(calendar.columns) == quote["weeks"] + 1
    assert calendar.rows[1].cells[0].text == "Kick-off" and calendar.rows[-1].cells[0].text == "Closing"


def test_markdown_quote_has_every_section():
    text = to_markdown(quote_dict())
    assert "### Milestone 1 : Tranche ferme" in text and "**Item 2.1 (SP2) : Modèle" in text
    assert "| Total bon de commande | 9 | 4 500,00 € | 225,00 € | 4 725,00 € | 945,00 € | 5 670,00 € |" in text
    assert "| Kick-off | ■ |" in text
