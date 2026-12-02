"""Doublures déterministes des modèles : les tests du moteur tournent sans télécharger
bge-m3 ni le reranker (CI rapide, résultats reproductibles)."""

import re
import zlib

import numpy as np

from rfp_engine.ingestion.text_utils import tokenize_fr

DIM = 64


class FakeEncoder:
    """Sac de mots haché : deux textes qui partagent des mots ont des vecteurs proches."""

    def get_sentence_embedding_dimension(self) -> int:
        return DIM

    def _vector(self, text: str) -> np.ndarray:
        vec = np.zeros(DIM, dtype=np.float32)
        vec[-1] = 0.01  # jamais nul : la similarité cosinus reste définie
        for token in tokenize_fr(text):
            vec[zlib.crc32(token.encode()) % (DIM - 1)] += 1.0
        return vec / np.linalg.norm(vec)

    def encode(self, texts, **_kwargs):
        if isinstance(texts, str):
            return self._vector(texts)
        return np.stack([self._vector(t) for t in texts])


class FakeReranker:
    """Score = part des mots de la question présents dans le passage."""

    def predict(self, pairs, **_kwargs):
        scores = []
        for query, passage in pairs:
            q, p = set(tokenize_fr(query)), set(tokenize_fr(passage))
            scores.append(len(q & p) / (len(q) or 1))
        return np.array(scores)


def citing_llm(needle: str, template: str):
    """Faux LLM qui cite l'extrait contenant `needle`, comme le ferait un bon modèle :
    le numéro d'un extrait dépend du classement, un test ne doit pas le deviner."""
    calls: list = []

    def llm(messages):
        calls.append(messages)
        blocks = re.findall(
            r"\[(\d+)\] \(.*?\)\n(.*?)(?=\n\n\[\d+\] \(|\n\nQuestion :)",
            messages[1]["content"],
            re.DOTALL,
        )
        n = next((num for num, text in blocks if needle in text), "1")
        return template.format(n=n)

    llm.calls = calls
    return llm
