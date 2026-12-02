"""API HTTP : dossiers de consultation (dépôt, manifeste, recherche, questions citées).

    uv run uvicorn rfp_engine.api.main:app --port 8000      # documentation : /docs
"""

from __future__ import annotations

import threading
import zipfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rfp_engine import __version__
from rfp_engine.api import legacy
from rfp_engine.config import get_settings
from rfp_engine.ingestion.loaders import ocr_available
from rfp_engine.retrieval.vector_store import SearchMode
from rfp_engine.service import DossierNotFoundError, DossierService

app = FastAPI(
    title="RFP Intelligence Engine",
    version=__version__,
    description="Analyse de dossiers d'appels d'offres pour N7 Consulting : RAG hybride cité.",
)
app.include_router(legacy.router)

_service_lock = threading.Lock()


def get_service(request: Request) -> DossierService:
    """Service créé à la première requête (démarrage instantané, modèles chargés à l'usage)."""
    with _service_lock:
        if getattr(request.app.state, "service", None) is None:
            request.app.state.service = DossierService(get_settings())
    return request.app.state.service


Service = Annotated[DossierService, Depends(get_service)]


@app.exception_handler(DossierNotFoundError)
def _not_found(_request: Request, exc: DossierNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": f"Dossier introuvable : {exc.args[0]}"})


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    doc_types: list[str] | None = Field(default=None, examples=[["rc", "qa"]])
    mode: SearchMode = "hybrid_rerank"


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=30)


def _public(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in h.items() if k != "embed_text"} for h in hits]


@app.get("/health")
def health(service: Service) -> dict[str, Any]:
    s = service.settings
    return {
        "status": "ok",
        "version": __version__,
        "dossiers": len(service.list()),
        "embedding_model": s.embedding_model,
        "reranker_model": s.reranker_model if s.use_reranker else None,
        "llm_model": s.llm_model,
        "ocr": s.ocr_enabled and ocr_available(),
    }


@app.post("/dossiers", status_code=201)
def create_dossier(
    service: Service,
    files: Annotated[list[UploadFile], File(description="Pièces du DCE et/ou archives .zip")],
    name: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    limit = service.settings.max_upload_mb * 1024 * 1024
    payload: list[tuple[str, bytes]] = []
    total = 0
    for upload in files:
        content = upload.file.read()
        total += len(content)
        if total > limit:
            raise HTTPException(413, f"Dépôt limité à {service.settings.max_upload_mb} Mo.")
        payload.append((upload.filename or "piece", content))
    title = (name or "").strip() or Path(files[0].filename or "dossier").stem
    try:
        return service.ingest(title, payload)
    except (ValueError, zipfile.BadZipFile) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/dossiers")
def list_dossiers(service: Service) -> list[dict[str, Any]]:
    return service.list()


@app.get("/dossiers/{dossier_id}")
def get_dossier(dossier_id: str, service: Service) -> dict[str, Any]:
    return service.get(dossier_id)


@app.delete("/dossiers/{dossier_id}", status_code=204)
def delete_dossier(dossier_id: str, service: Service) -> Response:
    service.delete(dossier_id)
    return Response(status_code=204)


@app.post("/dossiers/{dossier_id}/search")
def search_dossier(dossier_id: str, body: SearchRequest, service: Service) -> list[dict[str, Any]]:
    hits = service.search(
        dossier_id, body.query, top_k=body.top_k, doc_types=body.doc_types, mode=body.mode
    )
    return _public(hits)


@app.post("/dossiers/{dossier_id}/ask")
def ask_dossier(dossier_id: str, body: AskRequest, service: Service) -> dict[str, Any]:
    return service.ask(dossier_id, body.question, top_k=body.top_k).to_dict()
