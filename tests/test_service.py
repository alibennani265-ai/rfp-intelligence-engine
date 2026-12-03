import io
import time
import zipfile

import pytest
from qdrant_client import QdrantClient

from rfp_engine.config import Settings
from rfp_engine.service import DossierNotFoundError, DossierService
from tests.conftest import write_pdf
from tests.fakes import FakeEncoder, FakeReranker, citing_llm

RC = "ARTICLE 5 - CRITERES\nLot 2 : valeur technique 80 %, prix 20 %.\nDelai de validite des offres : 180 jours."
QR = "Question 3 : ponderation du lot 2 ?\nReponse : valeur technique 60 %, prix 40 %."
FILLER = "\n".join(f"Annexe {i} : plan de la salle {i}, surface utile et acces." for i in range(40))


@pytest.fixture
def service(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", qdrant_path=":memory:", ocr_enabled=False)
    llm = citing_llm("60 %", "Pour le lot 2 : valeur technique 60 % et prix 40 % [{n}].")

    svc = DossierService(
        settings, encoder=FakeEncoder(), reranker=FakeReranker(), llm=llm, client=QdrantClient(":memory:")
    )
    svc.llm_calls = llm.calls
    return svc


@pytest.fixture
def files(tmp_path):
    rc = write_pdf(tmp_path / "RC_211026.pdf", [RC, FILLER]).read_bytes()
    qr = write_pdf(tmp_path / "Liste_QR_181126.pdf", [QR]).read_bytes()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("annexes/Annexe_plan.txt", FILLER)
    return [("RC_211026.pdf", rc), ("../../Liste_QR_181126.pdf", qr), ("annexes.zip", archive.getvalue())]


def test_ingest_list_get_delete(service, files):
    manifest = service.ingest("AO MMI Lyon", files)
    assert manifest["dossier_id"] == "ao-mmi-lyon"
    assert {d["doc_type"] for d in manifest["documents"]} == {"rc", "qa", "annex"}
    assert (service.root / "ao-mmi-lyon" / "pieces" / "Liste_QR_181126.pdf").exists()
    assert service.list()[0]["n_documents"] == 3
    assert service.ingest("AO MMI Lyon", files)["dossier_id"] == "ao-mmi-lyon-2"

    service.delete("ao-mmi-lyon")
    with pytest.raises(DossierNotFoundError):
        service.get("ao-mmi-lyon")
    assert [d["dossier_id"] for d in service.list()] == ["ao-mmi-lyon-2"]


def test_search_can_target_a_piece_type(service, files):
    dossier_id = service.ingest("MMI", files)["dossier_id"]
    hits = service.search(dossier_id, "délai de validité des offres", top_k=3)
    assert hits[0]["metadata"]["doc_type"] == "rc"
    qa_hits = service.search(dossier_id, "pondération lot 2", doc_types=["qa"])
    assert qa_hits and all(h["metadata"]["doc_type"] == "qa" for h in qa_hits)


def test_questions_always_see_answers_and_amendments(service, files):
    dossier_id = service.ingest("MMI", files)["dossier_id"]
    hits = service.retrieve_for_question(dossier_id, "délai de validité des offres", top_k=1)
    assert [h["metadata"]["doc_type"] for h in hits] == ["rc", "qa"]

    answer = service.ask(dossier_id, "Quelle pondération pour le lot 2 ?")
    assert answer.grounded and "Liste_QR_181126.pdf" in service.llm_calls[-1][1]["content"]


def test_unknown_or_malicious_ids_are_not_found(service):
    for bad in ("inconnu", "../data", "A B"):
        with pytest.raises(DossierNotFoundError):
            service.get(bad)


def test_empty_upload_is_rejected(service):
    with pytest.raises(ValueError):
        service.ingest("Vide", [])


def test_failed_ingestion_leaves_nothing_behind(service):
    with pytest.raises(zipfile.BadZipFile):
        service.ingest("Cassé", [("dce.zip", b"pas un zip")])
    assert service.list() == [] and not (service.root / "casse").exists()


def test_background_analysis_produces_a_saved_report(service, files):
    dossier_id = service.ingest("MMI", files)["dossier_id"]
    assert service.analysis(dossier_id)["status"] == "absent"
    job = service.start_analysis(dossier_id)
    assert job["status"] == "running"
    for _ in range(100):
        state = service.analysis(dossier_id)
        if state["status"] != "running":
            break
        assert state["elapsed_s"] >= 0 and state["idle_s"] >= 0  # affichés par l'interface pendant l'analyse
        time.sleep(0.05)
    assert state["status"] == "done", state["error"]
    assert state["elapsed_s"] is None
    report = state["report"]
    assert report["dossier_id"] == dossier_id and report["decision"]["verdict"]
    assert (service.root / dossier_id / "analysis.json").exists()
    summary = next(d for d in service.list() if d["dossier_id"] == dossier_id)
    assert summary["verdict"] == report["decision"]["verdict"] and "days_left" in summary


def test_api_model_is_listed_but_unavailable_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    settings = Settings(data_dir=tmp_path, qdrant_path=":memory:", api_llm_model="mistral/mistral-large-latest")
    svc = DossierService(settings, encoder=FakeEncoder(), reranker=FakeReranker(), client=QdrantClient(":memory:"))
    models = svc.available_models()
    assert [m["available"] for m in models] == [True, False]
    with pytest.raises(ValueError):
        svc.resolve_model("mistral/mistral-large-latest")
    monkeypatch.setenv("MISTRAL_API_KEY", "factice")
    assert svc.resolve_model("mistral/mistral-large-latest") == "mistral/mistral-large-latest"


def test_model_labels_are_short_and_readable():
    from rfp_engine.service import model_label

    assert model_label("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free") == (
        "OpenRouter · nemotron-3-ultra-550b-a55b (gratuit)"
    )
    assert model_label("groq", "openai/gpt-oss-120b") == "Groq · gpt-oss-120b"


def test_chat_uses_the_dossier_and_the_n7_knowledge_base(service, files):
    kb = service.settings.data_dir / "past_studies"
    kb.mkdir(parents=True)
    (kb / "CATALOGUE.md").write_text(
        "# Filières\n\nLa filière MF2E couvre l'hydraulique, la thermique et la simulation des écoulements.\n",
        encoding="utf-8",
    )
    dossier_id = service.ingest("MMI", files)["dossier_id"]
    answer = service.chat("Quelle pondération pour le lot 2 ?", [], dossier_id=dossier_id)
    labels = {s.type_label for s in answer.sources}
    assert "Base de connaissances N7" in labels and answer.grounded
    assert service.chat("Bonjour", []).sources  # sans dossier : base N7 seule


def test_methodology_is_edited_by_conversation_and_can_be_undone(service, files):
    import json

    from tests.test_methodology import (
        FACTS,
        PRICING,
        REPLY,
        build_methodology,
        current_plan,
        retrieve,
    )

    dossier_id = service.ingest("MMI", files)["dossier_id"]
    with pytest.raises(ValueError, match="lancez d'abord l'analyse"):
        service.edit_methodology(dossier_id, "Ajoute une phase")
    method = build_methodology(pricing=PRICING, facts=FACTS, retrieve=retrieve, llm=lambda m: json.dumps(REPLY))
    report = {"pricing": {"total_jeh": 9}, "methodology": method.to_dict()}
    (service.root / dossier_id / "analysis.json").write_text(json.dumps(report), encoding="utf-8")

    def resizing_llm(messages):
        plan = current_plan(messages)
        plan["milestones"][0]["phases"][1]["items"][0]["jeh"] = 6
        return json.dumps({**plan, "message": "Modèle porté à 6 JEH."})

    service._llm = resizing_llm
    result = service.edit_methodology(dossier_id, "Passe le modèle à 6 JEH")
    assert result["message"] == "Modèle porté à 6 JEH." and result["methodology"]["jeh"] == 11
    assert any("chiffrage initial" in w for w in result["methodology"]["warnings"])
    state = service.analysis(dossier_id)["report"]
    assert state["methodology"]["jeh"] == 11 and state["methodology_undo"] == 1
    assert [t["role"] for t in state["methodology_chat"]] == ["user", "assistant"]

    assert service.undo_methodology(dossier_id)["methodology"]["jeh"] == 9
    assert service.analysis(dossier_id)["report"]["methodology_undo"] == 0
    with pytest.raises(ValueError, match="Aucune modification"):
        service.undo_methodology(dossier_id)


def test_the_assistant_answers_from_the_analysis_of_the_dossier(service, files):
    import json

    from tests.test_digest import report

    dossier_id = service.ingest("MMI", files)["dossier_id"]
    (service.root / dossier_id / "analysis.json").write_text(json.dumps(report()), encoding="utf-8")
    answer = service.chat("Pourquoi cette recommandation ?", dossier_id=dossier_id)
    labels = [s.type_label for s in answer.sources]
    assert labels[:3] == ["Analyse de l'outil"] * 3 and len(labels) > 3  # puis les extraits du dossier
