import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rfp_engine.api.main import app, get_service
from rfp_engine.config import Settings
from rfp_engine.service import DossierService
from tests.conftest import write_pdf
from tests.fakes import FakeEncoder, FakeReranker, citing_llm

RC = "ARTICLE 5 - CRITERES\nValeur technique 60 %, prix 40 %.\nDate limite : 15 decembre 2026 a 14 h."
FILLER = "\n".join(f"Annexe {i} : plan de la salle {i}, surface utile et acces." for i in range(40))


@pytest.fixture
def client(tmp_path):
    service = DossierService(
        Settings(data_dir=tmp_path, qdrant_path=":memory:", ocr_enabled=False, max_upload_mb=1),
        encoder=FakeEncoder(),
        reranker=FakeReranker(),
        llm=citing_llm("60 %", "Valeur technique 60 % et prix 40 % [{n}]."),
        client=QdrantClient(":memory:"),
    )
    app.dependency_overrides[get_service] = lambda: service
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def rc_pdf(tmp_path):
    return write_pdf(tmp_path / "RC_Dampierre.pdf", [RC, FILLER]).read_bytes()


def test_full_dossier_lifecycle(client, rc_pdf):
    created = client.post(
        "/dossiers", files=[("files", ("RC_Dampierre.pdf", rc_pdf, "application/pdf"))],
        data={"name": "Dampierre"},
    )
    assert created.status_code == 201, created.text
    dossier_id = created.json()["dossier_id"]
    assert dossier_id == "dampierre"
    assert created.json()["documents"][0]["doc_type"] == "rc"

    assert [d["dossier_id"] for d in client.get("/dossiers").json()] == ["dampierre"]
    assert client.get(f"/dossiers/{dossier_id}").json()["n_documents"] == 1

    hits = client.post(f"/dossiers/{dossier_id}/search", json={"query": "date limite", "top_k": 2}).json()
    assert hits and "embed_text" not in hits[0] and hits[0]["metadata"]["page_start"] == 1

    answer = client.post(f"/dossiers/{dossier_id}/ask", json={"question": "Quelle pondération ?"}).json()
    assert answer["grounded"] and answer["sources"][0]["location"].startswith("RC_Dampierre.pdf, p.")

    assert client.delete(f"/dossiers/{dossier_id}").status_code == 204
    assert client.get(f"/dossiers/{dossier_id}").status_code == 404


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["dossiers"] == 0


def test_upload_limits_and_errors(client):
    too_big = client.post("/dossiers", files=[("files", ("gros.pdf", b"0" * 1_200_000, "application/pdf"))])
    assert too_big.status_code == 413
    broken = client.post("/dossiers", files=[("files", ("dce.zip", b"pas un zip", "application/zip"))])
    assert broken.status_code == 400
    assert client.post("/dossiers/inconnu/ask", json={"question": "Date limite ?"}).status_code == 404
    assert client.post("/dossiers/x/search", json={"query": "a"}).status_code == 422


def test_models_and_analysis_routes(client, rc_pdf):
    assert client.get("/models").json()[0]["local"] is True
    dossier_id = client.post(
        "/dossiers", files=[("files", ("RC_Dampierre.pdf", rc_pdf, "application/pdf"))]
    ).json()["dossier_id"]
    assert client.post(f"/dossiers/{dossier_id}/analysis", json={}).status_code == 202
    assert client.get(f"/dossiers/{dossier_id}/analysis").json()["status"] in {"running", "done"}


def test_methodology_cannot_be_edited_before_the_analysis(client, rc_pdf):
    created = client.post("/dossiers", files=[("files", ("RC_Dampierre.pdf", rc_pdf, "application/pdf"))])
    dossier_id = created.json()["dossier_id"]
    response = client.post(f"/dossiers/{dossier_id}/methodology", json={"instruction": "Ajoute une phase"})
    assert response.status_code == 409 and "analyse" in response.json()["detail"]
    assert client.post(f"/dossiers/{dossier_id}/methodology/undo").status_code == 409
    assert client.post("/dossiers/inconnu/methodology", json={"instruction": "x"}).status_code == 404
