import json

from rfp_engine.analysis.digest import ANALYSIS_LABEL, digest
from rfp_engine.analysis.presales import run_analysis
from rfp_engine.synthesis.answering import to_sources
from rfp_engine.synthesis.assistant import (
    PINNED_SOURCE_CHARS,
    build_chat_messages,
    fit_sources,
)
from tests.test_presales import CHUNKS, fake_json_llm, retrieve

MANIFEST = {"documents": [{"candidate_form": True, "status": "ok", "type_label": "Acte d'engagement (AE)",
                           "filename": "1_AE.pdf"}]}


def report():
    result = run_analysis("dampierre", chunks=CHUNKS, manifest=MANIFEST, retrieve=retrieve, llm_json=fake_json_llm,
                          llm_text=lambda m: "Synthèse.", model="fake")
    return json.loads(json.dumps(result.to_dict(), default=str))


def test_the_assistant_sees_the_decision_the_market_sheet_and_the_methodology():
    hits = digest(report())
    titles = [h["section"] for h in hits]
    assert titles == ["Décision go / no-go, risques et chiffrage", "Fiche du marché", "Méthodologie proposée"]
    decision, _facts, method = (h["text"] for h in hits)
    assert "Recommandation : GO" in decision and "JEH" in decision and "frais de structure" in decision
    assert "Phase 1 · Cadrage" in method and "Modèle du bassin versant" in method
    assert all(h["metadata"]["type_label"] == ANALYSIS_LABEL for h in hits)
    assert digest(None) == [] and digest({"facts": []}) == []


def test_the_analysis_is_kept_whole_while_dossier_excerpts_share_the_rest():
    analysis = digest(report())
    long_text = "Le titulaire remet un rapport détaillé de la campagne de mesures. " * 60
    dossier = [{"id": f"d#{i}", "text": long_text, "metadata": {"source_file": f"P{i}.pdf"}} for i in range(8)]
    sources = fit_sources(to_sources(analysis + dossier))
    assert [s.text for s in sources[:3]] == [h["text"] for h in analysis]  # chacun sous PINNED_SOURCE_CHARS
    assert all(len(h["text"]) <= PINNED_SOURCE_CHARS + 2 for h in analysis)
    assert all(len(s.text) < 1_700 for s in sources[3:])
    system = build_chat_messages("Pourquoi GO ?", [], sources)[0]["content"]
    assert "[1] (Analyse de l'outil" in system and "Analyse de l'outil" in system.split("Règles", 1)[1]
