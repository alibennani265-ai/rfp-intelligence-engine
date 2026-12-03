import json
from datetime import date

from rfp_engine.analysis.facts import Fact
from rfp_engine.analysis.pricing import Task, build_pricing
from rfp_engine.analysis.quote import (
    QuoteItem,
    amounts,
    assemble,
    build_quote,
    schedule,
)

TASKS = [
    Task("Modèle hydraulique du bassin versant", "complexe"),
    Task("Calage sur la crue de référence", "moyenne"),
    Task("Tableau de bord des résultats", "simple"),
]
PRICING = build_pricing(TASKS, weeks=None, budget_ht=None, main_filiere="MF2E")
FACTS = {"objet": Fact("objet", "Objet", "identite", "Étude hydraulique"),
         "acheteur": Fact("acheteur", "Acheteur", "identite", "Parc naturel régional")}
PUBLIC = {"documents": [{"doc_type": "rc"}, {"doc_type": "cctp"}]}


def retrieve(_query):
    return [{"id": "d#1", "text": "Bassin versant de 405 ha, crue de mai 2016.", "section": "",
             "metadata": {"source_file": "CCTP.pdf", "doc_type": "cctp", "type_label": "CCTP", "page_start": 3}}]


def test_amounts_follow_the_n7_quote():
    # mêmes montants que le devis N7 de référence : 17 JEH
    assert amounts(17) == {"prestation_ht": 8500, "structure_fee_ht": 425, "total_ht": 8925, "vat": 1785,
                           "total_ttc": 10710}


def test_schedule_puts_framing_and_closing_on_their_own_weeks():
    items = [QuoteItem("Cadrage", 1, [], kind="framing"), QuoteItem("Modèle", 4, []), QuoteItem("Calage", 2, []),
             QuoteItem("Restitution", 1, [], kind="closing")]
    schedule(items, consultants=1)
    assert [(i.first_week, i.last_week) for i in items] == [(2, 2), (3, 6), (7, 8), (9, 9)]
    schedule(items, consultants=2)
    assert [(i.first_week, i.last_week) for i in items] == [(2, 2), (3, 4), (5, 5), (6, 6)]
    assert items[1].weeks_label == "semaines 3 à 4" and items[2].weeks_label == "semaine 5"


def test_the_model_cannot_add_or_drop_priced_work():
    data = {"milestones": [{"titre": "Étude", "phases": [{"titre": "Modélisation", "items": [
        {"tache": 1, "titre": "Modèle", "points": ["- Maillage", "Pluies", "Modèle", "point de trop"]},
        {"tache": 1, "titre": "Doublon"},
        {"tache": 9, "titre": "Tâche inventée"},
        {"titre": "Sans numéro"}]}]}]}
    milestones, warnings = assemble(data, PRICING)
    phases = milestones[0].phases
    assert [p.title for p in phases] == ["Cadrage", "Modélisation", "Rapport final et restitution"]
    assert [i.title for i in phases[1].items] == ["Modèle", "Calage sur la crue de référence",
                                                   "Tableau de bord des résultats"]
    assert phases[1].items[0].points == ["Maillage", "Pluies", "Modèle"]
    assert [i.code for p in phases for i in p.items] == ["1.1", "2.1", "2.2", "2.3", "3.1"]
    assert [i.sp for p in phases for i in p.items] == [1, 2, 3, 4, 5]
    assert sum(p.jeh for p in phases) == PRICING.total_jeh
    assert warnings and "Calage" in warnings[0]


def test_quote_from_the_model():
    reply = {
        "intitule": "Étude hydraulique du bassin", "resume": "Modélisation, calage", "contexte": "Le Parc veut agir.",
        "cadrage": {"titre": "Cadrage", "points": ["Réunion de lancement"]},
        "milestones": [{"titre": "Tranche ferme", "phases": [{"titre": "Modélisation", "items": [
            {"tache": 1, "titre": "Modèle", "points": ["Bassin de 405 ha"]},
            {"tache": 2, "titre": "Calage", "points": ["Crue de mai 2016, 12 stations"]},
            {"tache": 3, "titre": "Tableau de bord", "points": ["Indicateurs"]}]}]}],
        "livrables": "Rapport et modèle.", "remarques": ["Données fournies par l'acheteur."],
    }
    quote = build_quote(pricing=PRICING, facts=FACTS, manifest=PUBLIC, retrieve=retrieve,
                        llm=lambda m: json.dumps(reply), today=date(2026, 12, 3))
    assert quote.title == "Étude hydraulique du bassin" and quote.public and quote.valid_until == "02/01/2027"
    assert quote.jeh == PRICING.total_jeh == 9 and quote.amounts["total_ht"] == 4725
    assert quote.remarks[0] == "Données fournies par l'acheteur."
    assert any("frais de structure de 5 %" in r for r in quote.remarks)
    assert "notification du marché" in quote.deadline_text() and quote.schedule_text().startswith("Semaine 1 : kick-off.")
    assert any("12" in w for w in quote.warnings)  # « 12 stations » n'est pas dans les extraits
    data = quote.to_dict()
    json.dumps(data)
    assert data["calendar"][0] == {"label": "Kick-off", "kind": "milestone", "weeks": [1]}
    assert data["calendar"][-1]["label"] == "Closing" and data["weeks"] == quote.weeks
    assert data["recap"][-1]["label"] == "Total bon de commande" and data["recap"][-1]["total_ttc"] == 5670
    assert data["milestones"][0]["phases"][1]["items"][0]["heading"].startswith("Item 2.1 (SP2) : Modèle (semaines")


def test_a_failing_model_still_gives_a_quote_from_the_pricing():
    def failing(_messages):
        raise RuntimeError("quota dépassé")

    quote = build_quote(pricing=PRICING, facts=FACTS, manifest={"documents": []}, retrieve=retrieve,
                        llm=failing, today=date(2026, 12, 3))
    assert quote.jeh == PRICING.total_jeh and not quote.public
    assert any("non rédigée" in w for w in quote.warnings)
    assert "Convention dédiée" in quote.remarks[-1] and "acompte" in quote.deadline_text()


def test_no_priced_task_means_no_quote():
    empty = build_pricing([], weeks=None, budget_ht=None, main_filiere="SN")
    assert build_quote(pricing=empty, facts={}, manifest={}, retrieve=retrieve, llm=lambda m: "{}",
                       today=date(2026, 12, 3)) is None
