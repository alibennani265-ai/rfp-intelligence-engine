"""Recherche hybride sur une collection : vecteurs denses (Qdrant) + BM25, fusion RRF,
puis reranking par cross-encoder.

Chaque bloc indexé porte un identifiant stable (`id`) : le point Qdrant en dérive, si
bien qu'une réindexation remplace un bloc au lieu de le dupliquer. Un bloc peut fournir
un `embed_text` (texte précédé de sa pièce, page et section) : c'est lui qui est encodé
et passé au reranker, tandis que `text` reste le texte affiché et cité.
"""

from __future__ import annotations

import hashlib
import os
import threading
import uuid
from collections.abc import Sequence
from typing import Any, ClassVar, Literal

from loguru import logger
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from rank_bm25 import BM25Okapi

from rfp_engine.ingestion.text_utils import tokenize_fr
from rfp_engine.retrieval.models import embedding_dimension, load_encoder, load_reranker

SearchMode = Literal["dense", "bm25", "hybrid", "hybrid_rerank"]
RRF_K = 60
SCROLL_PAGE = 256


def _indexed_text(doc: dict[str, Any]) -> str:
    return doc.get("embed_text") or doc["text"]


def _doc_id(doc: dict[str, Any]) -> str:
    return str(doc.get("id") or hashlib.sha1(doc["text"].encode()).hexdigest()[:16])


class HybridSearchEngine:
    _shared_clients: ClassVar[dict[str, QdrantClient]] = {}  # un client par chemin (verrou exclusif)
    _clients_lock: ClassVar[threading.Lock] = threading.Lock()
    # Qdrant local n'est pas sûr entre fils pour les écritures (meta.json réécrit à chaque
    # création de collection) : créations, suppressions et insertions sont sérialisées.
    _write_lock: ClassVar[threading.RLock] = threading.RLock()

    def __init__(
        self,
        collection_name: str = "rfp_requirements",
        embedding_model: str = "BAAI/bge-m3",
        reranker_model: str = "BAAI/bge-reranker-v2-m3",
        use_reranker: bool = True,
        db_path: str = "data/qdrant_db",
        encoder: Any | None = None,
        reranker: Any | None = None,
        client: QdrantClient | None = None,
    ) -> None:
        """`db_path=":memory:"` donne une base isolée (évaluation, tests). `encoder`,
        `reranker` et `client` permettent de partager des objets déjà construits."""
        self.collection_name = collection_name
        self.db_path = db_path
        self.client = client or self._client_for(db_path)

        self.encoder = encoder or load_encoder(embedding_model)
        self.vector_size = embedding_dimension(self.encoder)
        self.use_reranker = use_reranker
        self.reranker = (reranker or load_reranker(reranker_model)) if use_reranker else None

        self._docs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self.bm25: BM25Okapi | None = None

        self._ensure_collection_exists()
        self._hydrate_from_qdrant()

    # ------------------------------------------------------------------ stockage

    @classmethod
    def _client_for(cls, db_path: str) -> QdrantClient:
        if db_path == ":memory:":
            return QdrantClient(":memory:")
        with cls._clients_lock:  # Qdrant local refuse un second client sur le même dossier
            if db_path not in cls._shared_clients:
                os.makedirs(db_path, exist_ok=True)
                cls._shared_clients[db_path] = QdrantClient(path=db_path)
            return cls._shared_clients[db_path]

    @property
    def documents(self) -> list[dict[str, Any]]:
        return [self._docs[i] for i in self._order]

    def _point_id(self, doc_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.collection_name}/{doc_id}"))

    def _ensure_collection_exists(self) -> None:
        with self._write_lock:
            if self.client.collection_exists(self.collection_name):
                return
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qm.VectorParams(size=self.vector_size, distance=qm.Distance.COSINE),
            )

    def reset_collection(self) -> None:
        self.drop_collection()
        self._ensure_collection_exists()

    def drop_collection(self) -> None:
        with self._write_lock:
            if self.client.collection_exists(self.collection_name):
                self.client.delete_collection(collection_name=self.collection_name)
        self._docs, self._order, self.bm25 = {}, [], None

    def _hydrate_from_qdrant(self) -> None:
        """Recharge tous les blocs (pagination complète, sans plafond) pour l'index BM25."""
        self._docs, self._order = {}, []
        offset = None
        while True:
            records, offset = self.client.scroll(
                collection_name=self.collection_name,
                limit=SCROLL_PAGE,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            for rec in records:
                payload = rec.payload or {}
                if payload.get("text"):
                    self._remember(
                        {
                            "id": payload.get("doc_id", str(rec.id)),
                            "section": payload.get("section", "N/A"),
                            "text": payload["text"],
                            "embed_text": payload.get("embed_text"),
                            "metadata": payload.get("metadata", {}),
                        }
                    )
            if offset is None:
                break
        self._rebuild_bm25()

    def _remember(self, doc: dict[str, Any]) -> None:
        if doc["id"] not in self._docs:
            self._order.append(doc["id"])
        self._docs[doc["id"]] = doc

    def _rebuild_bm25(self) -> None:
        docs = self.documents
        self.bm25 = BM25Okapi([tokenize_fr(_indexed_text(d)) for d in docs]) if docs else None

    def index_documents(self, docs: Sequence[dict[str, Any]], batch_size: int = 16) -> int:
        """Ajoute ou remplace des blocs ; renvoie le nombre de blocs écrits."""
        if not docs:
            return 0
        normalized = [
            {
                "id": _doc_id(doc),
                "section": doc.get("section", "N/A"),
                "text": doc["text"],
                "embed_text": doc.get("embed_text"),
                "metadata": doc.get("metadata", {}),
            }
            for doc in docs
        ]
        logger.info(f"Encodage de {len(normalized)} blocs pour '{self.collection_name}'...")
        vectors = self.encoder.encode(
            [_indexed_text(d) for d in normalized],
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        points = [
            qm.PointStruct(
                id=self._point_id(doc["id"]),
                vector=vector.tolist(),
                payload={
                    "doc_id": doc["id"],
                    "section": doc["section"],
                    "text": doc["text"],
                    "embed_text": doc["embed_text"],
                    "metadata": doc["metadata"],
                },
            )
            for doc, vector in zip(normalized, vectors, strict=True)
        ]
        with self._write_lock:
            for start in range(0, len(points), 256):
                self.client.upsert(collection_name=self.collection_name, points=points[start : start + 256])
        for doc in normalized:
            self._remember(doc)
        self._rebuild_bm25()
        return len(points)

    # ---------------------------------------------------------------- recherche

    @staticmethod
    def _qdrant_filter(doc_types: Sequence[str] | None) -> qm.Filter | None:
        if not doc_types:
            return None
        return qm.Filter(
            must=[qm.FieldCondition(key="metadata.doc_type", match=qm.MatchAny(any=list(doc_types)))]
        )

    @staticmethod
    def _hit(doc: dict[str, Any], score: float) -> dict[str, Any]:
        return {
            "id": doc["id"],
            "section": doc.get("section"),
            "text": doc["text"],
            "embed_text": doc.get("embed_text"),
            "metadata": doc.get("metadata", {}),
            "score": score,
        }

    def _dense_hits(
        self, query: str, limit: int, doc_types: Sequence[str] | None = None
    ) -> list[dict[str, Any]]:
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=self.encoder.encode(query).tolist(),
            query_filter=self._qdrant_filter(doc_types),
            limit=limit,
            with_payload=True,
        )
        hits = []
        for point in response.points:
            doc_id = (point.payload or {}).get("doc_id")
            if doc_id in self._docs:
                hits.append(self._hit(self._docs[doc_id], float(point.score)))
        return hits

    def _lexical_hits(
        self, query: str, limit: int, doc_types: Sequence[str] | None = None
    ) -> list[dict[str, Any]]:
        if not self.bm25:
            return []
        allowed = set(doc_types or ())
        scores = self.bm25.get_scores(tokenize_fr(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        docs = self.documents
        hits: list[dict[str, Any]] = []
        for idx in ranked:
            if scores[idx] <= 0 or len(hits) >= limit:
                break
            if allowed and docs[idx].get("metadata", {}).get("doc_type") not in allowed:
                continue
            hits.append(self._hit(docs[idx], float(scores[idx])))
        return hits

    @staticmethod
    def _rrf_fuse(*rankings: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Reciprocal Rank Fusion, clé = identifiant unique du bloc."""
        scores: dict[str, float] = {}
        registry: dict[str, dict[str, Any]] = {}
        for hits in rankings:
            for rank, item in enumerate(hits, start=1):
                key = str(item["id"])
                registry.setdefault(key, item)
                scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
        return [
            {**registry[k], "rrf_score": s, "score": s}
            for k, s in sorted(scores.items(), key=lambda x: x[1], reverse=True)
        ]

    def rerank(self, query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not (self.reranker and candidates):
            return candidates
        scores = self.reranker.predict(
            [(query, _indexed_text(c)) for c in candidates], batch_size=16, show_progress_bar=False
        )
        reranked = [{**c, "score": float(s)} for c, s in zip(candidates, scores, strict=True)]
        return sorted(reranked, key=lambda x: x["score"], reverse=True)

    def search(
        self,
        query: str,
        top_k: int = 5,
        mode: SearchMode = "hybrid_rerank",
        doc_types: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """`mode` permet l'ablation ; `doc_types` restreint aux pièces d'un type (« rc », « qa »…)."""
        if not self._docs:
            return []
        candidate_k = max(top_k * 3, 15)
        dense = self._dense_hits(query, candidate_k, doc_types) if mode != "bm25" else []
        lexical = self._lexical_hits(query, candidate_k, doc_types) if mode != "dense" else []
        if mode == "dense":
            return dense[:top_k]
        if mode == "bm25":
            return lexical[:top_k]
        fused = self._rrf_fuse(dense, lexical)[:candidate_k]
        if mode == "hybrid_rerank" and self.use_reranker:
            fused = self.rerank(query, fused)
        return fused[:top_k]

    def count(self) -> int:
        return len(self._docs)

    def close(self) -> None:
        pass
