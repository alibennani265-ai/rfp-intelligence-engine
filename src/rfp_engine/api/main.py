"""API HTTP : dossiers de consultation (dépôt, manifeste, recherche, questions citées).

    uv run uvicorn rfp_engine.api.main:app --port 8000      # documentation : /docs
"""

from __future__ import annotations

import threading
import zipfile
from pathlib import Path
from typing import Annotated, Any

from dotenv import load_dotenv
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
from loguru import logger
from pydantic import BaseModel, Field

from rfp_engine import __version__
from rfp_engine.config import get_settings
from rfp_engine.ingestion.loaders import ocr_available
from rfp_engine.retrieval.vector_store import SearchMode
from rfp_engine.service import DossierNotFoundError, DossierService
from rfp_engine.synthesis.llm import LLMError

load_dotenv()  # clés d'API éventuelles (GROQ_API_KEY...) lues par LiteLLM

app = FastAPI(
    title="RFP Intelligence Engine",
    version=__version__,
    description="Analyse de dossiers d'appels d'offres pour N7 Consulting : RAG hybride cité.",
)

_service_lock = threading.Lock()


def get_service(request: Request) -> DossierService:
    """Service créé à la première requête (démarrage instantané, modèles chargés à l'usage)."""
    with _service_lock:
        if getattr(request.app.state, "service", None) is None:
            settings = get_settings()
            # Journal persistant (erreurs, étapes d'analyse), ouvert avec le vrai service : les tests,
            # qui injectent le leur, n'y écrivent pas.
            log_path = settings.data_dir / "logs" / "api.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            logger.add(log_path, rotation="5 MB", retention=3, level="INFO", enqueue=True, backtrace=False)
            service = DossierService(settings)
            request.app.state.service = service
            threading.Thread(target=service.warm_up, daemon=True).start()
    return request.app.state.service


Service = Annotated[DossierService, Depends(get_service)]


@app.exception_handler(DossierNotFoundError)
def _not_found(_request: Request, exc: DossierNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": f"Dossier introuvable : {exc.args[0]}"})


@app.exception_handler(Exception)
def _unexpected(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception(f"Erreur non gérée : {exc!r}")
    return JSONResponse(status_code=500, content={"detail": f"Erreur interne : {type(exc).__name__} : {exc}"})


@app.exception_handler(LLMError)
def _llm_failed(_request: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": f"Le modèle n'a pas répondu : {exc}"})


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    doc_types: list[str] | None = Field(default=None, examples=[["rc", "qa"]])
    mode: SearchMode = "hybrid_rerank"


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=30)
    model: str | None = None


class AnalysisRequest(BaseModel):
    model: str | None = None


class MethodologyEdit(BaseModel):
    instruction: str = Field(min_length=1, max_length=2000)
    model: str | None = None


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    dossier_id: str | None = None
    model: str | None = None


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
    try:
        answer = service.ask(dossier_id, body.question, top_k=body.top_k, model=body.model)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return answer.to_dict()


@app.post("/chat")
def chat(body: ChatRequest, service: Service) -> dict[str, Any]:
    """Assistant : toute question, sur un dossier (optionnel), sur N7 ou en général."""
    try:
        answer = service.chat(
            body.question,
            [turn.model_dump() for turn in body.history],
            dossier_id=body.dossier_id,
            model=body.model,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return answer.to_dict()


@app.get("/models")
def list_models(service: Service) -> list[dict[str, Any]]:
    return service.available_models()


@app.post("/dossiers/{dossier_id}/analysis", status_code=202)
def start_analysis(dossier_id: str, body: AnalysisRequest, service: Service) -> dict[str, Any]:
    """Lance l'analyse d'avant-vente (fiche, risques, chiffrage, go / no-go) en arrière-plan."""
    try:
        return service.start_analysis(dossier_id, model=body.model)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/dossiers/{dossier_id}/analysis")
def get_analysis(dossier_id: str, service: Service) -> dict[str, Any]:
    """Progression de l'analyse en cours et dernier rapport disponible."""
    return service.analysis(dossier_id)


@app.post("/dossiers/{dossier_id}/methodology")
def edit_methodology(dossier_id: str, body: MethodologyEdit, service: Service) -> dict[str, Any]:
    """Modifie la méthodologie proposée selon une demande en français (« ajoute une phase de tests »)."""
    try:
        return service.edit_methodology(dossier_id, body.instruction, model=body.model)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/dossiers/{dossier_id}/methodology/undo")
def undo_methodology(dossier_id: str, service: Service) -> dict[str, Any]:
    """Revient à la version précédente de la méthodologie."""
    try:
        return service.undo_methodology(dossier_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
