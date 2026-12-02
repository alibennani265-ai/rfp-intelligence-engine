"""Chargement unique des modèles : un encodeur ou un reranker n'est jamais chargé deux
fois dans le même processus, quel que soit le nombre de collections ouvertes."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder, SentenceTransformer


@lru_cache(maxsize=4)
def load_encoder(model_name: str) -> SentenceTransformer:
    from sentence_transformers import SentenceTransformer

    logger.info(f"Chargement de l'encodeur {model_name}")
    encoder = SentenceTransformer(model_name)
    encoder.max_seq_length = 512
    return encoder


@lru_cache(maxsize=4)
def load_reranker(model_name: str) -> CrossEncoder:
    from sentence_transformers import CrossEncoder

    logger.info(f"Chargement du reranker {model_name}")
    return CrossEncoder(model_name)


def embedding_dimension(encoder: object, default: int = 1024) -> int:
    for attr in ("get_embedding_dimension", "get_sentence_embedding_dimension"):
        fn = getattr(encoder, attr, None)
        if fn is not None:
            return int(fn() or default)
    return default
