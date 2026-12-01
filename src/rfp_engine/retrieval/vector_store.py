import os
import uuid
from typing import Any, Literal

from loguru import logger
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from rfp_engine.ingestion.text_utils import tokenize_fr


SearchMode = Literal["dense", "bm25", "hybrid", "hybrid_rerank"]


class HybridSearchEngine:
    _shared_clients: dict[str, QdrantClient] = {}  # un client par chemin (Qdrant local = verrou exclusif)

    def __init__(
        self,
        collection_name: str = "rfp_requirements",
        embedding_model: str = "BAAI/bge-m3",
        reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        use_reranker: bool = True,
        db_path: str = "data/qdrant_db",
        encoder: SentenceTransformer | None = None,
        reranker: CrossEncoder | None = None,
    ) -> None:
        """`db_path=":memory:"` donne une base isolée (évaluation, tests) ; `encoder` / `reranker`
        permettent de partager des modèles déjà chargés entre plusieurs moteurs."""
        self.collection_name = collection_name
        self.db_path = db_path

        if db_path == ":memory:":
            self.client = QdrantClient(":memory:")
        else:
            os.makedirs(db_path, exist_ok=True)
            if db_path not in HybridSearchEngine._shared_clients:
                HybridSearchEngine._shared_clients[db_path] = QdrantClient(path=db_path)
            self.client = HybridSearchEngine._shared_clients[db_path]

        self.encoder = encoder or SentenceTransformer(embedding_model)
        self.encoder.max_seq_length = 512
        dimension_fn = getattr(
            self.encoder, "get_embedding_dimension", None
        ) or getattr(self.encoder, "get_sentence_embedding_dimension")
        self.vector_size: int = dimension_fn() or 1024
        self.use_reranker = use_reranker
        self.reranker = (
            (reranker or CrossEncoder(reranker_model)) if use_reranker else None
        )
        self.bm25: BM25Okapi | None = None
        self.documents: list[dict[str, Any]] = []

        self._ensure_collection_exists()
        self._hydrate_lexical_index_from_qdrant()

    def _ensure_collection_exists(self) -> None:
        collections = [col.name for col in self.client.get_collections().collections]
        if self.collection_name not in collections:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self.vector_size, distance=Distance.COSINE
                ),
            )

    def reset_collection(self) -> None:
        collections = [col.name for col in self.client.get_collections().collections]
        if self.collection_name in collections:
            self.client.delete_collection(collection_name=self.collection_name)
        self._ensure_collection_exists()
        self.documents = []
        self.bm25 = None

    def _hydrate_lexical_index_from_qdrant(self) -> None:
        records, _ = self.client.scroll(
            collection_name=self.collection_name,
            limit=2000,
            with_payload=True,
            with_vectors=False,
        )
        self.documents = [
            {
                "id": (rec.payload or {}).get("doc_id", str(rec.id)),
                "section": (rec.payload or {}).get("section", "N/A"),
                "text": (rec.payload or {}).get("text", ""),
                "metadata": (rec.payload or {}).get("metadata", {}),
            }
            for rec in records
            if (rec.payload or {}).get("text")
        ]
        if self.documents:
            self.bm25 = BM25Okapi([tokenize_fr(doc["text"]) for doc in self.documents])

    def index_documents(self, docs: list[dict[str, Any]]) -> None:
        if not docs:
            return
        logger.info(f"Encodage de {len(docs)} blocs pour '{self.collection_name}'...")
        embeddings = self.encoder.encode(
            [doc["text"] for doc in docs],
            batch_size=16,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        points = [
            PointStruct(
                id=str(
                    uuid.uuid5(
                        uuid.NAMESPACE_DNS,
                        f"{self.collection_name}_{doc.get('id', idx)}_{doc['text'][:80]}",
                    )
                ),
                vector=vector.tolist(),
                payload={
                    "doc_id": str(doc.get("id", f"doc_{idx}")),
                    "section": doc.get("section", "N/A"),
                    "text": doc["text"],
                    "metadata": doc.get("metadata", {}),
                },
            )
            for idx, (doc, vector) in enumerate(zip(docs, embeddings, strict=True))
        ]
        self.client.upsert(collection_name=self.collection_name, points=points)
        self._hydrate_lexical_index_from_qdrant()

    def _dense_hits(self, query: str, limit: int) -> list[dict[str, Any]]:
        query_vector = self.encoder.encode(query).tolist()
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            limit=limit,
            with_payload=True,
        )
        raw_points = response.points if hasattr(response, "points") else response
        return [
            {
                "id": (res.payload or {}).get("doc_id"),
                "section": (res.payload or {}).get("section"),
                "text": (res.payload or {}).get("text"),
                "score": float(getattr(res, "score", 0.0)),
                "metadata": (res.payload or {}).get("metadata", {}),
            }
            for res in raw_points
            if (res.payload or {}).get("text")
        ]

    def _lexical_hits(self, query: str, limit: int) -> list[dict[str, Any]]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(tokenize_fr(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [
            {**self.documents[idx], "score": float(scores[idx])}
            for idx in ranked[:limit]
            if scores[idx] > 0
        ]

    @staticmethod
    def _rrf_fuse(
        dense_hits: list[dict[str, Any]], lexical_hits: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        rrf_scores: dict[str, float] = {}
        registry: dict[str, dict[str, Any]] = {}
        for hits in (dense_hits, lexical_hits):
            for rank, item in enumerate(hits, start=1):
                k = str(item["id"] or item["text"][:60])
                registry[k] = item
                rrf_scores[k] = rrf_scores.get(k, 0.0) + 1.0 / (60 + rank)
        return [
            {**registry[k], "rrf_score": score}
            for k, score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        ]

    def search(
        self, query: str, top_k: int = 5, mode: SearchMode = "hybrid_rerank"
    ) -> list[dict[str, Any]]:
        """`mode` permet l'ablation : dense seul, BM25 seul, fusion RRF, fusion + cross-encoder."""
        if not self.documents:
            return []
        candidate_k = max(top_k * 3, 15)
        dense_hits = self._dense_hits(query, candidate_k) if mode != "bm25" else []
        lexical_hits = self._lexical_hits(query, candidate_k) if mode != "dense" else []
        if mode == "dense":
            return dense_hits[:top_k]
        if mode == "bm25":
            return lexical_hits[:top_k]

        fused = self._rrf_fuse(dense_hits, lexical_hits)[:candidate_k]
        if mode == "hybrid_rerank" and self.use_reranker and self.reranker and fused:
            ce_scores = self.reranker.predict([(query, c["text"]) for c in fused])
            for c, score in zip(fused, ce_scores, strict=True):
                c["score"] = float(score)
            fused.sort(key=lambda x: x["score"], reverse=True)
        return fused[:top_k]

    def close(self) -> None:
        pass
