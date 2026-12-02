"""Tests de l'interface : export Markdown et rendu Streamlit (AppTest) sans API réelle."""

import json
from pathlib import Path

import pytest

from rfp_engine.analysis.presales import run_analysis
from rfp_engine.ui import app as ui_app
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
    assert "| Modèle hydraulique | MF2E | 8 | 4 000 € |" in text
    assert "- [ ] Mémoire technique" in text


class FakeClient:
    def __init__(self, report):
        self._report = report

    def health(self):
        return {"status": "ok"}

    def models(self):
        return [{"id": "ollama/llama3.1:8b", "label": "Local · llama3.1:8b", "local": True, "available": True}]

    def dossiers(self):
        return [{"dossier_id": "dampierre", "name": MANIFEST["name"]}]

    def dossier(self, _dossier_id):
        return MANIFEST

    def analysis(self, _dossier_id):
        return {"status": "done", "progress": 1.0, "report": self._report, "model": "fake", "error": None}


def test_app_renders_a_full_analysis(report, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(ui_app, "api", lambda: FakeClient(report))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert report["decision"]["verdict"] in html and "Étude hydraulique Dampierre" in html
    assert {m.label for m in at.metric} >= {"Charge", "Prix indicatif", "Intervenants"}


def test_app_explains_when_the_api_is_down(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("API_URL", "http://127.0.0.1:9")
    ui_app.api.clear()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("make run-api" in e.value for e in at.error)
