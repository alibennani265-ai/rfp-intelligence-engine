import json
from datetime import date

from rfp_engine.analysis.facts import GROUPS, Fact, coerce, parse_json_object
from rfp_engine.analysis.presales import run_analysis
from rfp_engine.analysis.pricing import Task, build_pricing
from rfp_engine.analysis.risks import RiskFinding
from rfp_engine.analysis.scoring import decide, plausible_budget


def hit(cid, text, doc_type="rc", page=1):
    return {"id": cid, "text": text, "section": "", "score": 1.0,
            "metadata": {"source_file": f"{doc_type}.pdf", "doc_type": doc_type, "type_label": doc_type.upper(),
                         "page_start": page, "page_end": page, "precedence": 4}}


CHUNKS = [
    hit("d/rc#1", "Date limite de réception des offres : 15 décembre 2026 à 14 h. Variantes interdites."),
    hit("d/rc#2", "Critères : valeur technique 30 %, prix 30 %, équipe 20 %, délai 20 %. Négociation possible."),
    hit("d/cctp#1", "Étude hydraulique du ruissellement et des crues sur un bassin de 405 ha, simulation des écoulements.", "cctp"),
    hit("d/rc#3", "Tranche ferme de 8 semaines maximum. Pièces : DC1, DC2, mémoire technique, DPGF."),
]
FIELDS = {
    "acheteur": {"valeur": "Parc naturel régional", "sources": [1]},
    "date_limite": {"valeur": "15 décembre 2026 à 14 h", "sources": [1]},
    "date_limite_iso": {"valeur": "2026-12-15", "sources": [1]},
    "criteres": {"valeur": ["Valeur technique : 30 %", "Prix : 30 %", "Équipe : 20 %", "Délai : 20 %"], "sources": [2]},
    "poids_prix": {"valeur": "30 %", "sources": [2]},
    "negociation": {"valeur": "Négociation possible", "sources": [2]},
    "variantes": {"valeur": "Variantes interdites", "sources": [1]},
    "delai_semaines": {"valeur": 8, "sources": [4]},
    "pieces_offre": {"valeur": ["Mémoire technique", "DPGF"], "sources": [4]},
    "budget_ht": {"valeur": "99 999", "sources": [3]},  # chiffre absent des extraits : doit être signalé
}


QUOTE_JSON = {
    "intitule": "Étude hydraulique du bassin versant",
    "resume": "Modélisation, calage, restitution des résultats",
    "contexte": "Le Parc naturel régional souhaite comprendre le ruissellement sur un bassin de 405 ha.",
    "cadrage": {"titre": "Cadrage et collecte des données", "points": ["Réunion de lancement", "Collecte", "Planning"]},
    "milestones": [{"titre": "Tranche ferme", "phases": [
        {"titre": "Modélisation", "items": [
            {"tache": 1, "titre": "Modèle du bassin versant", "points": ["Maillage", "Pluies de projet", "Modèle"]},
            {"tache": 2, "titre": "Calage", "points": ["Crue de référence", "Ajustement", "Note de calage"]}]},
        {"titre": "Restitution des résultats", "items": [{"tache": 3, "titre": "Tableau de bord", "points": []}]}]}],
    "restitution": {"titre": "Rapport final et restitution", "points": ["Rapport", "Présentation", "Fichiers"]},
    "livrables": "Rapport, modèle hydraulique et tableau de bord.",
    "remarques": ["Données topographiques fournies par l'acheteur."],
}


def fake_json_llm(messages):
    user = messages[1]["content"]
    if "méthodologie d'une proposition" in messages[0]["content"]:
        return json.dumps(QUOTE_JSON)
    if "tâches techniques" in messages[0]["content"]:
        return json.dumps({"taches": [
            {"intitule": "Modèle hydraulique du bassin versant", "complexite": "complexe", "sources": [3]},
            {"intitule": "Calage sur la crue de mai 2016", "complexite": "moyenne", "sources": [3]},
            {"intitule": "Tableau de bord des résultats", "complexite": "simple"},
            {"intitule": "Rédaction du rapport final", "complexite": "moyenne"},
        ]})
    wanted = [f.key for g in GROUPS for f in g.fields if f'"{f.key}"' in user]
    return "Voici le JSON :\n```json\n" + json.dumps({k: FIELDS[k] for k in wanted if k in FIELDS}) + "\n```"


def retrieve(_query):
    return CHUNKS


def test_full_analysis_on_a_small_dossier():
    steps = []
    report = run_analysis(
        "dampierre", chunks=CHUNKS, manifest={"documents": [
            {"candidate_form": True, "status": "ok", "type_label": "Acte d'engagement (AE)", "filename": "1_AE.pdf"}]},
        retrieve=retrieve, llm_json=fake_json_llm, llm_text=lambda m: "Synthèse.", model="fake",
        today=date(2026, 12, 2), progress=lambda label, value: steps.append((label, value)),
    )
    facts = {f.key: f for f in report.facts}
    assert facts["date_limite_iso"].value == "2026-12-15"
    assert facts["poids_prix"].value == 30.0
    assert facts["criteres"].sources[0].location == "rc.pdf, p. 1"
    assert facts["budget_ht"].unverified == ["99999"]
    assert not facts["lots"].found

    # JEH par complexité, filière par vocabulaire, rédaction comptée dans le pilotage
    assert [(p.filiere, p.jeh) for p in report.pricing.packages] == [("MF2E", 4), ("MF2E", 2), ("SN", 1)]
    assert report.pricing.excluded == ["Rédaction du rapport final"]
    assert report.pricing.piloting_jeh == 2 and report.pricing.total_jeh == 9
    assert (report.pricing.jeh_low, report.pricing.jeh_high) == (7, 12)
    assert report.pricing.team == {"MF2E": 1, "SN": 1}
    assert report.filieres[0].code == "MF2E"

    assert report.decision.days_left == 13
    profitability = next(a for a in report.decision.axes if a.name == "Rentabilité")
    assert not any("Budget" in f.label for f in profitability.factors)  # chiffre non vérifié ignoré
    assert report.decision.verdict in {"GO", "GO sous conditions"}
    texts = " ".join(r.text for r in report.recommendations)
    assert "CV nominatifs" in texts and "délai est noté" in texts and "Variantes interdites" in texts
    assert [c.piece for c in report.checklist][:2] == ["Mémoire technique", "DPGF"]
    assert any("Acte d'engagement" in c.piece for c in report.checklist)
    assert report.summary == "Synthèse." and steps[-1] == ("Terminé", 1.0)
    assert ("Méthodologie et devis", 0.8) in steps

    # devis au format N7 : mêmes JEH que le chiffrage
    assert report.quote is not None and report.quote.jeh == report.pricing.total_jeh == 9
    assert [p.title for p in report.quote.phases] == [
        "Cadrage", "Modélisation", "Restitution des résultats", "Rapport final et restitution"]

    data = report.to_dict()
    json.dumps(data, default=str)
    assert data["decision"]["overall"] == report.decision.overall
    assert data["quote"]["total_ht"] == 4725 and data["quote"]["milestones"][0]["phases"][1]["jeh"] == 6


def test_blocking_risk_forces_no_go():
    pricing = build_pricing([Task("Développement web", "complexe")], weeks=None, budget_ht=None, main_filiere="SN")
    risk = RiskFinding("regie", "Prestation en régie", "bloquant", "", "")
    decision = decide({}, [risk], [], pricing, date(2026, 12, 1))
    assert decision.verdict == "NO-GO" and decision.blocking == ["Prestation en régie"]


def test_passed_deadline_is_blocking():
    deadline = Fact("date_limite_iso", "Date", "calendrier", "2026-11-01")
    pricing = build_pricing([], weeks=None, budget_ht=None, main_filiere="SN")
    decision = decide({"date_limite_iso": deadline}, [], [], pricing, date(2026, 12, 1))
    assert decision.verdict == "NO-GO" and decision.days_left < 0


def test_json_and_value_parsing():
    assert parse_json_object('blabla {"a": 1} fin') == {"a": 1}
    assert parse_json_object("pas de json") == {}
    assert coerce("50 000 € HT", "number") == 50000.0
    assert coerce("8,5 semaines", "number") == 8.5
    assert coerce("15/12/2026", "date") is None
    assert coerce("null", "text") is None
    assert coerce("DC1", "list") == ["DC1"]


def test_implausible_budget_is_ignored():
    assert plausible_budget({"budget_ht": Fact("budget_ht", "Budget", "financier", 1.0)}) is None
    assert plausible_budget({"budget_ht": Fact("budget_ht", "Budget", "financier", 25000.0)}) == 25000.0


def test_sources_alternate_between_queries_and_respect_the_size_budget():
    from rfp_engine.analysis.facts import MAX_PROMPT_CHARS, gather_sources

    long_text = "x" * (MAX_PROMPT_CHARS // 2)
    rankings = {
        "q1": [hit("a#1", long_text), hit("a#2", long_text), hit("a#3", "court")],
        "q2": [hit("b#1", "réponse courte"), hit("a#1", long_text)],
    }
    hits = gather_sources(lambda q: rankings[q], ["q1", "q2"])
    assert [h["id"] for h in hits][:2] == ["a#1", "b#1"]  # chaque requête est représentée
    assert sum(len(h["text"]) for h in hits) <= MAX_PROMPT_CHARS


def test_a_failing_theme_is_reported_not_hidden():
    def failing_llm(messages):
        if "Pièces à fournir" in messages[1]["content"]:
            raise RuntimeError("Request too large")
        return fake_json_llm(messages)

    report = run_analysis("d", chunks=CHUNKS, manifest={"documents": []}, retrieve=retrieve,
                          llm_json=failing_llm, llm_text=lambda m: "", model="fake", today=date(2026, 12, 2))
    assert any("Pièces à fournir : Request too large" in w for w in report.warnings)


def test_unreadable_answers_and_missing_tasks_are_reported():
    report = run_analysis("d", chunks=CHUNKS, manifest={"documents": []}, retrieve=retrieve,
                          llm_json=lambda m: "Je réfléchis encore…", llm_text=lambda m: "", model="fake",
                          today=date(2026, 12, 2))
    assert any("réponse du modèle illisible" in w for w in report.warnings)
    assert any("chiffrage impossible" in w for w in report.warnings)
