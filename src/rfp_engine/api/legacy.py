"""Anciennes routes « un PDF à la fois », gardées tant que l'interface Streamlit actuelle
les utilise. Les moteurs sont créés à la première requête et partagent les modèles."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from loguru import logger
from pydantic import BaseModel

from rfp_engine.config import get_settings
from rfp_engine.ingestion.parser import RFPParser
from rfp_engine.ingestion.study_ingestor import N7PastStudyIngestor
from rfp_engine.retrieval.vector_store import HybridSearchEngine
from rfp_engine.synthesis.generator import N7BiddingDossier, RFPSynthesizer

router = APIRouter(tags=["legacy"], deprecated=True)


def _engine(collection: str) -> HybridSearchEngine:
    s = get_settings()
    return HybridSearchEngine(
        collection_name=collection,
        embedding_model=s.embedding_model,
        reranker_model=s.reranker_model,
        use_reranker=s.use_reranker,
        db_path=s.qdrant_path,
    )


@lru_cache
def rfp_engine() -> HybridSearchEngine:
    return _engine("rfp_requirements")


@lru_cache
def knowledge_engine() -> HybridSearchEngine:
    engine = _engine("n7_past_studies")
    if not engine.documents and os.path.isdir("data/past_studies"):
        N7PastStudyIngestor(collection_name="n7_past_studies", engine=engine).ingest_all()
    return engine


@lru_cache
def synthesizer() -> RFPSynthesizer:
    return RFPSynthesizer(model_name=get_settings().llm_model)


class IngestResponse(BaseModel):
    status: str
    filename: str
    total_requirements: int
    message: str = "Document indexé avec succès."


class ChatRequest(BaseModel):
    question: str
    top_k: int = 6


class ChatResponse(BaseModel):
    question: str
    answer: str
    sources: list[dict[str, Any]]


def _public(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in h.items() if k != "embed_text"} for h in hits]


@router.post("/upload", response_model=IngestResponse)
def upload_pdf(file: Annotated[UploadFile, File(...)]) -> IngestResponse:
    safe_name = Path(file.filename or "").name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont acceptés.")
    save_path = Path("data") / safe_name
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_bytes(file.file.read())

    engine = rfp_engine()
    engine.reset_collection()
    docs = [
        {
            "id": f"{save_path.stem}:{r.requirement_id}",
            "section": f"[CCTP CLIENT] {r.section}",
            "text": r.text,
            "metadata": r.metadata,
        }
        for r in RFPParser(str(save_path)).parse()
    ]
    engine.index_documents(docs)
    return IngestResponse(status="ok", filename=safe_name, total_requirements=len(docs))


@router.post("/ingest-past-studies")
def ingest_past_studies() -> dict[str, Any]:
    engine = knowledge_engine()
    engine.reset_collection()
    count = N7PastStudyIngestor(collection_name="n7_past_studies", engine=engine).ingest_all()
    return {"status": "ok", "total_chunks": count, "message": f"{count} blocs CNJE & N7 indexés."}


@router.post("/chat", response_model=ChatResponse)
def chat_with_rfp(request: ChatRequest) -> ChatResponse:
    rfp_docs = rfp_engine().search(query=request.question, top_k=request.top_k)
    n7_docs = knowledge_engine().search(
        query=f"{request.question} études réalisées N7 Consulting compétences filières ENSEEIHT tarif JEH",
        top_k=4,
    )
    for d in n7_docs:
        d["section"] = f"[EXPÉRIENCE & COMPÉTENCES N7] {d.get('section', 'N7')}"
    legal_docs = knowledge_engine().search(
        query=f"{request.question} cadre légal CNJE régie pénalités de retard garantie propriété intellectuelle",
        top_k=4,
    )
    for d in legal_docs:
        d["section"] = f"[CADRE LÉGAL CNJE] {d.get('section', 'CNJE')}"
    seen: set[str] = set()
    combined = []
    for doc in rfp_docs + n7_docs + legal_docs:
        if doc["id"] not in seen:
            seen.add(doc["id"])
            combined.append(doc)
    answer = synthesizer().answer_question(request.question, combined)
    return ChatResponse(question=request.question, answer=answer, sources=_public(combined))


@router.get("/dossier-n7", response_model=N7BiddingDossier)
def generate_n7_dossier() -> N7BiddingDossier:
    engine = rfp_engine()
    if not engine.documents:
        raise HTTPException(status_code=400, detail="Aucun document indexé. Déposez d'abord un PDF.")

    all_docs = engine.documents
    seen: set[str] = set()
    aggregated: list[dict[str, Any]] = []

    def _add(doc: dict[str, Any]) -> None:
        if doc["id"] not in seen:
            seen.add(doc["id"])
            aggregated.append(doc)

    for doc in all_docs[:4]:
        _add(doc)
    for query in (
        "objet prestations missions livrables architecture développement technique",
        "pénalités indemnités de retard déplafonnées plafond sanction mise en demeure",
        "régie intégration équipe feuille de temps horaires sous-traitance astreinte",
        "garantie maintenance responsabilité civile propriété intellectuelle résiliation",
        "budget montant maximum minimum commande délais exécution durée",
    ):
        for doc in engine.search(query=query, top_k=4):
            _add(doc)
    for doc in all_docs[-3:]:
        _add(doc)

    n7_and_legal = knowledge_engine().search(
        query="filières ENSEEIHT études passées N7 Consulting tarif JEH règles CNJE pénalités régie garantie PI",
        top_k=5,
    )
    try:
        return synthesizer().generate_dossier(aggregated[:22], legal_chunks=n7_and_legal)
    except Exception as exc:
        logger.exception("Erreur lors de la génération du dossier N7")
        raise HTTPException(status_code=500, detail=f"Erreur génération dossier : {exc}") from exc
