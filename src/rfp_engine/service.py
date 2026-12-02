"""Service « dossiers » : ingestion, recherche et questions, indépendant du transport HTTP.

Chaque dossier a son répertoire (`data/dossiers/<id>/pieces`), son manifeste JSON et sa
collection Qdrant (`dossier_<id>`). Les modèles sont chargés à la première utilisation
et partagés entre dossiers.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loguru import logger

from rfp_engine.config import Settings
from rfp_engine.ingestion.dossier import load_dossier, slugify
from rfp_engine.retrieval.vector_store import HybridSearchEngine, SearchMode
from rfp_engine.synthesis.answering import LLM, Answer, answer_question

DOSSIER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
OVERRIDE_TYPES = ("qa", "amendment")


class DossierNotFoundError(KeyError):
    pass


class DossierService:
    def __init__(
        self,
        settings: Settings,
        *,
        encoder: Any | None = None,
        reranker: Any | None = None,
        llm: LLM | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings
        self.root = settings.dossiers_dir
        self.root.mkdir(parents=True, exist_ok=True)
        self._encoder, self._reranker, self._llm, self._client = encoder, reranker, llm, client
        self._engines: dict[str, HybridSearchEngine] = {}

    # ---------------------------------------------------------------- internes

    def _engine(self, dossier_id: str) -> HybridSearchEngine:
        if dossier_id not in self._engines:
            self._engines[dossier_id] = HybridSearchEngine(
                collection_name=f"dossier_{dossier_id}",
                embedding_model=self.settings.embedding_model,
                reranker_model=self.settings.reranker_model,
                use_reranker=self.settings.use_reranker,
                db_path=self.settings.qdrant_path,
                encoder=self._encoder,
                reranker=self._reranker,
                client=self._client,
            )
        return self._engines[dossier_id]

    def _llm_client(self) -> LLM:
        if self._llm is None:
            from rfp_engine.synthesis.llm import litellm_chat

            self._llm = litellm_chat(
                self.settings.llm_model,
                api_base=self.settings.ollama_base_url,
                timeout_s=self.settings.llm_timeout_s,
            )
        return self._llm

    def _dir(self, dossier_id: str) -> Path:
        if not DOSSIER_ID.match(dossier_id):
            raise DossierNotFoundError(dossier_id)
        return self.root / dossier_id

    def _new_id(self, name: str) -> str:
        base = slugify(name, max_len=40)
        candidate, n = base, 2
        while (self.root / candidate).exists():
            candidate, n = f"{base}-{n}", n + 1
        return candidate

    # ----------------------------------------------------------------- dossiers

    def ingest(self, name: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
        """Crée un dossier à partir de fichiers (pièces isolées et/ou archives zip)."""
        if not files:
            raise ValueError("Aucun fichier reçu.")
        dossier_id = self._new_id(name)
        pieces = self.root / dossier_id / "pieces"
        pieces.mkdir(parents=True)
        for filename, content in files:
            safe = Path(filename).name  # jamais de chemin fourni par le client
            if not safe or safe.startswith("."):
                continue
            (pieces / safe).write_bytes(content)

        try:
            dossier = load_dossier(
                pieces, name=name, dossier_id=dossier_id, ocr=self.settings.ocr_enabled
            )
            engine = self._engine(dossier_id)
            engine.reset_collection()
            engine.index_documents(dossier.index_records())
        except Exception:  # pas de dossier à moitié créé
            self._engines.pop(dossier_id, None)
            shutil.rmtree(self.root / dossier_id, ignore_errors=True)
            raise

        manifest = {**dossier.manifest(), "created_at": datetime.now(UTC).isoformat()}
        (self.root / dossier_id / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(f"Dossier '{dossier_id}' : {manifest['n_documents']} pièces indexées.")
        return manifest

    def list(self) -> list[dict[str, Any]]:
        summaries = []
        for path in sorted(self.root.glob("*/manifest.json")):
            m = json.loads(path.read_text(encoding="utf-8"))
            summaries.append(
                {k: m.get(k) for k in ("dossier_id", "name", "n_documents", "n_chunks", "by_status", "created_at")}
            )
        return summaries

    def get(self, dossier_id: str) -> dict[str, Any]:
        path = self._dir(dossier_id) / "manifest.json"
        if not path.exists():
            raise DossierNotFoundError(dossier_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, dossier_id: str) -> None:
        self.get(dossier_id)
        self._engine(dossier_id).drop_collection()
        self._engines.pop(dossier_id, None)
        shutil.rmtree(self._dir(dossier_id))

    # --------------------------------------------------------------- recherche

    def search(
        self,
        dossier_id: str,
        query: str,
        *,
        top_k: int | None = None,
        doc_types: list[str] | None = None,
        mode: SearchMode = "hybrid_rerank",
    ) -> list[dict[str, Any]]:
        self.get(dossier_id)
        return self._engine(dossier_id).search(
            query, top_k=top_k or self.settings.retrieve_k, mode=mode, doc_types=doc_types
        )

    def retrieve_for_question(self, dossier_id: str, question: str, top_k: int | None = None):
        """Extraits pertinents + meilleurs extraits des Q&R et avenants, qui peuvent
        corriger le règlement : une réponse ne doit pas citer une règle déjà modifiée."""
        hits = self.search(dossier_id, question, top_k=top_k)
        if self.settings.override_k:
            seen = {h["id"] for h in hits}
            overrides = self.search(
                dossier_id, question, top_k=self.settings.override_k, doc_types=list(OVERRIDE_TYPES)
            )
            hits += [h for h in overrides if h["id"] not in seen]
        return hits

    def ask(self, dossier_id: str, question: str, top_k: int | None = None) -> Answer:
        hits = self.retrieve_for_question(dossier_id, question, top_k)
        return answer_question(question, hits, self._llm_client())
