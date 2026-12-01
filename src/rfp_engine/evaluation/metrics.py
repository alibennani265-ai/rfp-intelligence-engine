"""Métriques de retrieval fondées sur des preuves (evidence), pas sur des mots-clés isolés.

Un passage est *pertinent* s'il contient au moins une des preuves attendues pour la question
(comparaison normalisée : casse, apostrophes, espaces). Les métriques ne dépendent donc ni des
identifiants de chunks ni de la stratégie de découpage, ce qui permet de comparer des
configurations de chunking entre elles.
"""

import math
import re
import unicodedata
from collections.abc import Sequence
from typing import Any

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'", "­": ""})


def normalize(text: str) -> str:
    """Minuscule, apostrophes typographiques unifiées, espaces réduits, tirets recollés."""
    text = unicodedata.normalize("NFKC", text).translate(_APOSTROPHES).lower()
    text = re.sub(r"\s*-\s*", "-", text)  # artefact d'extraction PDF : « sous -traiter »
    return re.sub(r"\s+", " ", text).strip()


def contains_evidence(text: str, evidences: Sequence[str]) -> bool:
    haystack = normalize(text)
    return any(normalize(ev) in haystack for ev in evidences)


def relevance_flags(
    retrieved: Sequence[dict[str, Any]], evidences: Sequence[str]
) -> list[bool]:
    """Un booléen par passage récupéré, dans l'ordre du classement."""
    return [contains_evidence(doc.get("text", ""), evidences) for doc in retrieved]


def hit_at_k(flags: Sequence[bool], k: int) -> float:
    return 1.0 if any(flags[:k]) else 0.0


def reciprocal_rank(flags: Sequence[bool], k: int) -> float:
    for rank, relevant in enumerate(flags[:k], start=1):
        if relevant:
            return 1.0 / rank
    return 0.0


def evidence_recall_at_k(
    retrieved: Sequence[dict[str, Any]], evidences: Sequence[str], k: int
) -> float:
    """Part des preuves attendues retrouvées dans le top-k (utile pour les questions multi-clauses)."""
    if not evidences:
        return 0.0
    top_text = normalize(" ".join(doc.get("text", "") for doc in retrieved[:k]))
    return sum(normalize(ev) in top_text for ev in evidences) / len(evidences)


def ndcg_at_k(flags: Sequence[bool], k: int, n_relevant: int) -> float:
    """nDCG binaire ; n_relevant = nombre de passages pertinents existant dans le corpus."""
    if n_relevant <= 0:
        return 0.0
    dcg = sum(1.0 / math.log2(i + 1) for i, rel in enumerate(flags[:k], start=1) if rel)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(n_relevant, k) + 1))
    return dcg / ideal
