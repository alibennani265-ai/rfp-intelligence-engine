"""Tests de l'interface : export Markdown et rendu des pages Streamlit (AppTest), API simulée."""

import json
from pathlib import Path

import pytest

from rfp_engine.analysis.presales import run_analysis
from rfp_engine.ui import state
from rfp_engine.ui.report import to_markdown
from tests.test_presales import CHUNKS, fake_json_llm, retrieve

APP = str(Path(__file__).resolve().parents[1] / "app.py")  # AppTest résout un chemin relatif depuis tests/
MANIFEST = {
    "dossier_id": "dampierre",
    "name": "Étude hydraulique Dampierre",
    "n_documents": 2,
    "n_chunks": 4,
    "documents": [
        {"relative_path": "0_RC.pdf", "type_label": "Règlement de la consultation (RC)", "status": "ok",
         "pages": 15, "chunks": 3, "candidate_form": False, "warnings": [], "filename": "0_RC.pdf"},
        {"relative_path": "1_AE.pdf", "type_label": "Acte d'engagement (AE)", "status": "ok",
         "pages": 2, "chunks": 1, "candidate_form": True, "warnings": [], "filename": "1_AE.pdf"},
    ],
}


@pytest.fixture(scope="module")
def report():
    result = run_analysis(
        "dampierre", chunks=CHUNKS, manifest=MANIFEST, retrieve=retrieve,
        llm_json=fake_json_llm, llm_text=lambda m: "Dossier hydraulique cohérent avec MF2E.", model="fake",
    )
    return json.loads(json.dumps(result.to_dict(), default=str))  # tel que renvoyé par l'API


def test_markdown_export_contains_every_section(report):
    text = to_markdown(MANIFEST, report)
    for heading in ("# Dossier d'avant-vente : Étude hydraulique Dampierre", "## Décision", "## Fiche du marché",
                    "## Risques", "## Chiffrage et équipe", "## Réponse à préparer", "## Pièces à rendre"):
        assert heading in text
    assert "| Modèle hydraulique du bassin versant | complexe | MF2E | 4 | 2 000 € |" in text
    assert "| Cadrage, rapport final et restitution | forfait |" in text
    assert "frais de structure (5 %)" in text
    assert "- [ ] Mémoire technique" in text


def test_reports_from_a_previous_version_are_upgraded(report):
    from rfp_engine.ui.report import normalize

    old = json.loads(json.dumps(report))
    for key in ("piloting_jeh", "jeh_low", "jeh_high", "price_low_ht", "price_high_ht", "excluded", "legacy",
                "structure_fee_ht", "total_ht"):
        (old if key == "legacy" else old["pricing"]).pop(key, None)
    upgraded = normalize(old)
    assert upgraded["legacy"] and upgraded["pricing"]["jeh_low"] == report["pricing"]["total_jeh"]
    assert upgraded["pricing"]["total_ht"] == round(upgraded["pricing"]["price_ht"] * 1.05)
    first = normalize({"quote": {"title": "Étude", "milestones": []}, "pricing": {}})  # format du premier jour
    assert "quote" not in first and first["methodology"]["assumptions"] == []
    partial = normalize({"methodology": {"title": "Étude", "jeh": 4, "weeks": 3}, "pricing": {}})
    assert partial["methodology"]["assumptions"] == [] and partial["methodology"]["deliverables"] == ""
    assert "## Chiffrage et équipe" in to_markdown(MANIFEST, old)


class FakeClient:
    def __init__(self, report):
        self._report = report
        self.questions = []
        self.edits = []
        self.running = False

    def health(self):
        return {"status": "ok", "version": "test", "dossiers": 1, "embedding_model": "bge-m3",
                "reranker_model": "bge-reranker", "ocr": False}

    def models(self):
        return [{"id": "ollama/llama3.1:8b", "label": "Local · llama3.1:8b", "local": True, "available": True}]

    def dossiers(self):
        return [{"dossier_id": "dampierre", "name": MANIFEST["name"], "n_documents": 2, "verdict": "GO",
                 "score": 80, "days_left": 13, "deadline": "15 décembre", "objet": "Étude hydraulique"}]

    def dossier(self, _dossier_id):
        return MANIFEST

    def analysis(self, _dossier_id):
        if self.running:
            return {"status": "running", "progress": 0.2, "step": "Fiche : critères de jugement", "report": None,
                    "model": "groq/openai/gpt-oss-120b", "error": None, "elapsed_s": 75, "idle_s": 200}
        return {"status": "done", "progress": 1.0, "report": self._report, "model": "fake", "error": None}

    def edit_methodology(self, dossier_id, instruction, model):
        self.edits.append((dossier_id, instruction))
        return {"methodology": self._report["methodology"], "message": "Fait."}

    def chat(self, question, history, dossier_id, model):
        self.questions.append((question, dossier_id))
        return {"text": "Réponse [1].", "sources": [], "cited": [], "abstained": False, "general": True,
                "grounded": False, "unverified_figures": [], "invalid_citations": []}


@pytest.fixture
def fake(report, monkeypatch):
    client = FakeClient(report)
    monkeypatch.setattr(state, "api", lambda: client)
    return client


def test_dashboard_lists_dossiers_as_cards(fake):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Étude hydraulique Dampierre" in html and "J-13" in html
    assert {b.label for b in at.button} >= {"Ouvrir", "Questions", "Nouvel appel d'offres"}
    assert "Prochaine remise" in html


def _analysis_page():
    import streamlit as st

    from rfp_engine.ui.views import analysis

    st.session_state.setdefault("dossier_id", "dampierre")
    analysis.render()


def test_analysis_page_shows_decision_pricing_and_risks(fake, report):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_analysis_page, default_timeout=30).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert report["decision"]["verdict"] in html and "n7-step current" in html
    assert "Charge estimée" in html and "Prix indicatif HT" in html
    assert any(b.label == "Suite : Fiche du marché →" for b in at.button)

    at.session_state["section"] = "Chiffrage"
    at.run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Total HT, frais de structure compris" in html and "Découpage de la mission" in html

    at.session_state["section"] = "Méthodologie"
    at.run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Méthodologie proposée" in html and "1.1 · Cadrage" in html and "Hypothèses à faire valider" in html
    assert "Retravailler avec l&#x27;IA" in html  # apostrophe échappée dans le titre HTML
    next(b for b in at.button if b.label.startswith("Ajoute une phase de tests")).click().run()
    assert not at.exception
    assert fake.edits == [("dampierre", "Ajoute une phase de tests et de recette avant la restitution")]
    assert "n7-step current" in html and "Préparer la réponse" in html


def test_running_analysis_shows_its_steps_and_warns_when_stalled(fake):
    from streamlit.testing.v1 import AppTest

    fake.running = True
    at = AppTest.from_function(_analysis_page, default_timeout=30).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Analyse en cours" in html and "✓ Dates clés" in html and '<div class="current">Critères de jugement…' in html
    assert "1 min 15 s" in html
    assert any("Aucune avancée" in w.value for w in at.warning)


def test_progress_steps_follow_the_rounded_progress():
    from rfp_engine.ui import theme

    assert '<div class="current">Dates clés…' in theme.progress_steps(0.1)  # étape 1 sur 10
    assert '<div class="current">Méthodologie…' in theme.progress_steps(0.8)
    assert '<div class="current">Synthèse…' in theme.progress_steps(0.9)
    assert theme.plural(1, "pièce") == "1 pièce" and theme.plural(3, "pièce") == "3 pièces"


def _assistant_page():
    import streamlit as st

    from rfp_engine.ui.views import assistant

    st.session_state.setdefault("chat_context", "dampierre")
    assistant.render()


def test_assistant_answers_a_suggestion(fake):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_assistant_page, default_timeout=30).run()
    assert not at.exception
    suggestion = next(b for b in at.button if b.label.startswith("Pourquoi cette recommandation"))
    suggestion.click().run()
    assert fake.questions and fake.questions[0][1] == "dampierre"
