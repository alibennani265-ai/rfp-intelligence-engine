"""Réponse à une question sur un dossier, fondée sur des extraits numérotés et citée.

Garde-fous, tous vérifiables sans LLM :
- chaque extrait fourni au modèle porte sa pièce, sa page, sa date et sa priorité ;
- les citations [n] sont contrôlées (une citation hors de la liste est signalée) ;
- chaque chiffre de la réponse est recherché dans les extraits cités : un chiffre
  absent est marqué « non vérifié » plutôt que présenté comme sûr ;
- sans extrait, ou si le modèle déclare l'information absente, la réponse est une
  abstention explicite.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

ABSTAIN_MARKER = "INFORMATION ABSENTE DU DOSSIER"
LLM = Callable[[list[dict[str, str]]], str]

SYSTEM_PROMPT = f"""Tu es l'analyste appels d'offres de N7 Consulting, Junior-Entreprise de l'ENSEEIHT.
Tu réponds à une question sur un dossier de consultation à partir des seuls extraits fournis.

Règles :
1. Après chaque affirmation, cite l'extrait qui la justifie entre crochets : [2] ou [1][3].
2. Recopie chiffres, pourcentages, montants et dates exactement comme dans l'extrait. N'en invente aucun.
3. Si des extraits se contredisent, la pièce de plus haute priorité l'emporte (questions/réponses et
   modifications du DCE, puis règlement de la consultation, puis cahiers des clauses, puis le reste) ;
   à priorité égale, la plus récente. Signale la contradiction en une phrase.
4. Si les extraits ne permettent pas de répondre, écris exactement « {ABSTAIN_MARKER} », puis dis
   en une phrase ce qu'il faudrait vérifier ou demander à l'acheteur.
5. Réponds en français, de façon directe et concise."""


@dataclass(frozen=True)
class Source:
    n: int
    chunk_id: str
    source_file: str
    doc_type: str
    type_label: str
    page_start: int | None
    page_end: int | None
    section: str
    doc_date: str | None
    precedence: int
    score: float
    text: str

    @property
    def location(self) -> str:
        if self.page_start is None:
            return self.source_file
        if self.page_start == self.page_end or self.page_end is None:
            return f"{self.source_file}, p. {self.page_start}"
        return f"{self.source_file}, p. {self.page_start}-{self.page_end}"


@dataclass
class Answer:
    question: str
    text: str
    sources: list[Source]
    cited: list[int] = field(default_factory=list)
    invalid_citations: list[int] = field(default_factory=list)
    unverified_figures: list[str] = field(default_factory=list)
    abstained: bool = False
    general: bool = False  # réponse de culture générale, volontairement sans citation

    @property
    def grounded(self) -> bool:
        """Réponse citée, sans citation invalide ni chiffre introuvable dans ses sources."""
        return bool(self.cited) and not self.invalid_citations and not self.unverified_figures

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["grounded"] = self.grounded
        for source in data["sources"]:
            source["location"] = Source(**source).location
        return data


def to_sources(hits: Sequence[dict[str, Any]]) -> list[Source]:
    sources = []
    for n, hit in enumerate(hits, start=1):
        meta = hit.get("metadata") or {}
        sources.append(
            Source(
                n=n,
                chunk_id=str(hit.get("id")),
                source_file=meta.get("source_file", "?"),
                doc_type=meta.get("doc_type", "unknown"),
                type_label=meta.get("type_label", "Pièce"),
                page_start=meta.get("page_start"),
                page_end=meta.get("page_end"),
                section=hit.get("section") or "",
                doc_date=meta.get("doc_date"),
                precedence=int(meta.get("precedence", 0)),
                score=float(hit.get("score", 0.0)),
                text=hit["text"],
            )
        )
    return sources


def build_messages(question: str, sources: Sequence[Source]) -> list[dict[str, str]]:
    blocks = []
    for s in sources:
        details = [s.type_label, s.location]
        if s.section:
            details.append(s.section)
        if s.doc_date:
            details.append(f"daté du {s.doc_date}")
        details.append(f"priorité {s.precedence}")
        blocks.append(f"[{s.n}] ({' — '.join(details)})\n{s.text}")
    user = "Extraits du dossier :\n\n" + "\n\n".join(blocks) + f"\n\nQuestion : {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


_CITATION = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")
# Certains modèles (GPT-OSS) citent « 【1】 » ou « 【1†source】 » : ramené à « [1] ».
_ALT_CITATION = re.compile(r"[【〔［]\s*(\d+(?:\s*[,;]\s*\d+)*)[^】〕］]*[】〕］]")


def normalize_citations(text: str) -> str:
    return _ALT_CITATION.sub(r"[\1]", text)
# « 50 000 » est un nombre, « 2026 14 » (année puis heure) en est deux.
_FIGURE = re.compile(r"\d{1,3}(?:[  .]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")


def parse_citations(text: str, n_sources: int) -> tuple[list[int], list[int]]:
    numbers = {int(x) for group in _CITATION.findall(text) for x in re.split(r"[,;]", group)}
    valid = sorted(n for n in numbers if 1 <= n <= n_sources)
    return valid, sorted(numbers - set(valid))


def _squash(text: str) -> str:
    return re.sub(r"[\s  .]", "", unicodedata.normalize("NFKC", text)).replace(",", ".")


def unverified_figures(text: str, sources: Sequence[Source]) -> list[str]:
    """Chiffres de la réponse introuvables dans les extraits (« 50 000 » = « 50000 »)."""
    body = _CITATION.sub(" ", text)
    haystack = _squash(" ".join(s.text for s in sources))
    missing = []
    for raw in _FIGURE.findall(body):
        figure = raw.strip(" .,")
        if figure and _squash(figure) not in haystack and figure not in missing:
            missing.append(figure)
    return missing


def _is_abstention(text: str) -> bool:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()
    return "INFORMATION ABSENTE" in folded


def answer_question(question: str, hits: Sequence[dict[str, Any]], llm: LLM) -> Answer:
    sources = to_sources(hits)
    if not sources:
        return Answer(
            question=question,
            text=f"{ABSTAIN_MARKER} : aucun extrait pertinent n'a été trouvé.",
            sources=[],
            abstained=True,
        )
    text = normalize_citations(llm(build_messages(question, sources)).strip())
    cited, invalid = parse_citations(text, len(sources))
    abstained = _is_abstention(text)
    cited_sources = [s for s in sources if s.n in cited]
    return Answer(
        question=question,
        text=text,
        sources=sources,
        cited=cited,
        invalid_citations=invalid,
        unverified_figures=[] if abstained else unverified_figures(text, cited_sources or sources),
        abstained=abstained,
    )
