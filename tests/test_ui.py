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
    assert "| Pilotage, rédaction et restitutions |" in text
    assert "- [ ] Mémoire technique" in text


def test_reports_from_a_previous_version_are_upgraded(report):
    from rfp_engine.ui.report import normalize

    old = json.loads(json.dumps(report))
    for key in ("piloting_jeh", "jeh_low", "jeh_high", "price_low_ht", "price_high_ht", "excluded", "legacy"):
        (old if key == "legacy" else old["pricing"]).pop(key, None)
    upgraded = normalize(old)
    assert upgraded["legacy"] and upgraded["pricing"]["jeh_low"] == report["pricing"]["total_jeh"]
    assert "## Chiffrage et équipe" in to_markdown(MANIFEST, old)


class FakeClient:
    def __init__(self, report):
        self._report = report
        self.questions = []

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
        return {"status": "done", "progress": 1.0, "report": self._report, "model": "fake", "error": None}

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
    assert {b.label for b in at.button} >= {"Voir l'analyse", "Poser une question", "+ Nouvel appel d'offres"}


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
    assert report["decision"]["verdict"] in html
    assert {m.label for m in at.metric} >= {"Charge estimée", "Prix indicatif", "Charge", "Prix HT"}


def _assistant_page():
    import streamlit as st

    from rfp_engine.ui.views import assistant

    st.session_state.setdefault("chat_context", "dampierre")
    assistant.render()


def test_assistant_answers_a_suggestion(fake):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_assistant_page, default_timeout=30).run()
    assert not at.exception
    suggestion = next(b for b in at.button if b.label.startswith("Quels sont les critères"))
    suggestion.click().run()
    assert fake.questions and fake.questions[0][1] == "dampierre"
