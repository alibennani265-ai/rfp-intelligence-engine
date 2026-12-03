import json

import pytest

from rfp_engine.analysis.facts import Fact
from rfp_engine.analysis.methodology import (
    MethodItem,
    Methodology,
    assemble,
    build_methodology,
    edit_methodology,
    schedule,
    to_plan,
)
from rfp_engine.analysis.pricing import Task, build_pricing
from rfp_engine.synthesis.answering import to_sources

TASKS = [
    Task("Modèle hydraulique du bassin versant", "complexe"),
    Task("Calage sur la crue de référence", "moyenne"),
    Task("Tableau de bord des résultats", "simple"),
]
PRICING = build_pricing(TASKS, weeks=None, budget_ht=None, main_filiere="MF2E")
FACTS = {"objet": Fact("objet", "Objet", "identite", "Étude hydraulique"),
         "acheteur": Fact("acheteur", "Acheteur", "identite", "Parc naturel régional")}
REPLY = {
    "intitule": "Étude hydraulique du bassin", "resume": "Modélisation, calage", "contexte": "Le Parc veut agir.",
    "cadrage": {"titre": "Cadrage", "points": ["Réunion de lancement"]},
    "milestones": [{"titre": "Tranche ferme", "phases": [{"titre": "Modélisation", "items": [
        {"tache": 1, "titre": "Modèle", "points": ["Bassin de 405 ha"]},
        {"tache": 2, "titre": "Calage", "points": ["Crue de mai 2016, 12 stations"]},
        {"tache": 3, "titre": "Tableau de bord", "points": ["Indicateurs"]}]}]}],
    "livrables": "Rapport et modèle.", "hypotheses": ["Données fournies par l'acheteur."],
}


def retrieve(_query):
    return [{"id": "d#1", "text": "Bassin versant de 405 ha, crue de mai 2016.", "section": "",
             "metadata": {"source_file": "CCTP.pdf", "doc_type": "cctp", "type_label": "CCTP", "page_start": 3}}]


def test_schedule_puts_framing_and_closing_on_their_own_weeks():
    items = [MethodItem("Cadrage", 1, [], kind="framing"), MethodItem("Modèle", 4, []), MethodItem("Calage", 2, []),
             MethodItem("Restitution", 1, [], kind="closing")]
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
    assert sum(p.jeh for p in phases) == PRICING.total_jeh
    assert warnings and "Calage" in warnings[0]


def test_methodology_from_the_model():
    method = build_methodology(pricing=PRICING, facts=FACTS, retrieve=retrieve, llm=lambda m: json.dumps(REPLY))
    assert method.title == "Étude hydraulique du bassin" and method.assumptions == ["Données fournies par l'acheteur."]
    assert method.jeh == PRICING.total_jeh == 9
    assert [i.code for i in method.items] == ["1.1", "2.1", "2.2", "2.3", "3.1"]
    assert any("12" in w for w in method.warnings)  # « 12 stations » n'est pas dans les extraits
    data = method.to_dict()
    json.dumps(data)
    assert data["weeks"] == method.weeks and data["milestones"][0]["phases"][1]["jeh"] == 7
    assert data["milestones"][0]["phases"][1]["items"][0]["weeks_label"].startswith("semaine")
    again = Methodology.from_dict(data).finalize()
    assert again.to_dict()["milestones"] == data["milestones"]


def test_a_failing_model_still_gives_a_methodology_from_the_pricing():
    def failing(_messages):
        raise RuntimeError("quota dépassé")

    method = build_methodology(pricing=PRICING, facts=FACTS, retrieve=retrieve, llm=failing)
    assert method.jeh == PRICING.total_jeh and any("non rédigée" in w for w in method.warnings)


def test_no_priced_task_means_no_methodology():
    empty = build_pricing([], weeks=None, budget_ht=None, main_filiere="SN")
    assert build_methodology(pricing=empty, facts={}, retrieve=retrieve, llm=lambda m: "{}") is None


def current_plan(messages):
    """Méthodologie envoyée au modèle, relue comme il la voit."""
    text = messages[1]["content"].split("Méthodologie actuelle :\n", 1)[1]
    return json.loads(text.split("\n\nExtraits", 1)[0])


def test_a_request_reshapes_the_methodology_and_the_code_redoes_the_numbers():
    current = build_methodology(pricing=PRICING, facts=FACTS, retrieve=retrieve,
                                llm=lambda m: json.dumps(REPLY)).to_dict()
    seen = []

    def llm(messages):
        seen.append(messages)
        plan = current_plan(messages)
        plan["milestones"][0]["phases"].insert(-1, {"titre": "Tests", "items": [
            {"titre": "Recette sur site", "type": "tache", "jeh": "3", "points": ["Essais sur 4 capteurs"]}]})
        plan["message"] = "J'ai ajouté une phase de tests de 3 JEH avant la restitution."
        return json.dumps(plan)

    instruction = "Ajoute une phase de tests de 3 JEH sur 4 capteurs"
    method, message = edit_methodology(current, instruction, to_sources(retrieve("")), llm)
    assert "Demande : Ajoute une phase de tests" in seen[0][1]["content"]
    assert message.startswith("J'ai ajouté une phase de tests")
    assert [p.title for p in method.phases] == ["Cadrage", "Modélisation", "Tests", "Rapport final et restitution"]
    assert method.jeh == current["jeh"] + 3 and [i.kind for i in method.items][-1] == "closing"
    assert [i.code for i in method.phases[2].items] == ["3.1"] and method.phases[3].items[0].code == "4.1"
    assert not method.warnings  # « 3 » et « 4 » viennent de la demande, pas d'une invention
    assert to_plan(method.to_dict())["milestones"][0]["phases"][2]["items"][0]["type"] == "tache"


def test_an_unusable_reply_changes_nothing():
    current = build_methodology(pricing=PRICING, facts=FACTS, retrieve=retrieve,
                                llm=lambda m: json.dumps(REPLY)).to_dict()
    with pytest.raises(ValueError, match="illisible"):
        edit_methodology(current, "Ajoute une phase", [], lambda m: "désolé")
    with pytest.raises(ValueError, match="vide"):
        edit_methodology(current, "Supprime tout", [], lambda m: json.dumps({"milestones": [], "message": "ok"}))
