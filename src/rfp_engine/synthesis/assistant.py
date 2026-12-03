"""Assistant conversationnel : toute question, sur le dossier, sur N7 ou en général.

Les faits tirés du dossier ou de la base N7 sont cités et vérifiés comme dans `answering` ;
une réponse de culture générale est permise mais signalée comme telle, sans citation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from rfp_engine.domain import n7
from rfp_engine.synthesis.answering import (
    LLM,
    Answer,
    Source,
    normalize_citations,
    parse_citations,
    to_sources,
    unverified_figures,
)

MAX_HISTORY_MESSAGES = 6
# Taille de l'invite bornée pour tenir dans les quotas par minute des API gratuites (≈ 5 000 jetons).
MAX_SOURCE_CHARS = 9_000
SOURCE_CHARS_RANGE = (600, 1_600)
MAX_HISTORY_CHARS = 1_200
PINNED_DOC_TYPE = "analysis"  # résumé de l'analyse d'avant-vente : jamais raccourci au-delà de son plafond
PINNED_SOURCE_CHARS = 2_200

ASSISTANT_PROMPT = f"""Tu es l'assistant du pôle commercial de N7 Consulting, Junior-Entreprise de
l'ENSEEIHT (filières SN, 3EA et MF2E ; le JEH est facturé {n7.JEH_PRICE_HT} € HT, soit environ
{n7.HOURS_PER_JEH} h de travail d'un étudiant). Tu aides à analyser des appels d'offres, décider
d'y répondre et préparer la réponse.

Règles :
1. Pour tout fait tiré d'un extrait fourni, cite-le entre crochets : [2] ou [1][3]. Recopie
   chiffres, montants et dates exactement.
2. Si des extraits du dossier se contredisent, la pièce de plus haute priorité l'emporte
   (questions/réponses et modifications du DCE, puis règlement, puis cahiers des clauses) ;
   signale la contradiction.
3. Tu peux répondre avec tes connaissances générales (méthode, rédaction d'un mémoire technique,
   commande publique, ingénierie) : ne cite alors aucun extrait et termine la phrase par
   « (connaissance générale) ».
4. Les extraits « Analyse de l'outil » résument l'analyse d'avant-vente faite par l'outil : décision
   go / no-go et ses raisons, risques, chiffrage en JEH, équipe et méthodologie proposée. Cite-les
   comme les autres pour toute question sur la décision, le prix, l'équipe ou la méthodologie.
5. Si la question porte sur le dossier et que les extraits ne contiennent pas la réponse,
   écris « INFORMATION ABSENTE DU DOSSIER » et dis ce qu'il faudrait vérifier ou demander.
6. Réponds en français, de façon structurée et concise."""


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def fit_sources(sources: Sequence[Source], budget: int = MAX_SOURCE_CHARS) -> list[Source]:
    """Raccourcit chaque extrait pour que l'ensemble tienne dans le budget, sans en retirer aucun ;
    le résumé de l'analyse passe d'abord, les extraits du dossier se partagent le reste."""
    if not sources:
        return []
    pinned = [s for s in sources if s.doc_type == PINNED_DOC_TYPE]
    rest = [s for s in sources if s.doc_type != PINNED_DOC_TYPE]
    left = budget - sum(min(len(s.text), PINNED_SOURCE_CHARS) for s in pinned)
    low, high = SOURCE_CHARS_RANGE
    cap = max(low, min(high, left // len(rest))) if rest else high
    return [
        replace(s, text=_clip(s.text, PINNED_SOURCE_CHARS if s.doc_type == PINNED_DOC_TYPE else cap))
        for s in sources
    ]


def _sources_block(sources: Sequence[Source]) -> str:
    if not sources:
        return "Aucun extrait fourni pour cette question."
    blocks = []
    for s in sources:
        details = [s.type_label, s.location]
        if s.doc_date:
            details.append(f"daté du {s.doc_date}")
        blocks.append(f"[{s.n}] ({' — '.join(details)})\n{s.text}")
    return "\n\n".join(blocks)


def build_chat_messages(
    question: str, history: Sequence[dict[str, str]], sources: Sequence[Source]
) -> list[dict[str, str]]:
    messages = [
        {"role": "system", "content": f"{ASSISTANT_PROMPT}\n\nExtraits disponibles :\n\n{_sources_block(sources)}"}
    ]
    for turn in list(history)[-MAX_HISTORY_MESSAGES:]:
        if turn.get("role") in {"user", "assistant"} and turn.get("content"):
            messages.append({"role": turn["role"], "content": _clip(str(turn["content"]), MAX_HISTORY_CHARS)})
    messages.append({"role": "user", "content": question})
    return messages


def retrieval_query(question: str, history: Sequence[dict[str, str]]) -> str:
    """Une relance courte (« et pour le lot 2 ? ») est complétée par la question précédente."""
    previous = next((t["content"] for t in reversed(history) if t.get("role") == "user"), "")
    return f"{previous} {question}".strip() if previous and len(question) < 80 else question


def chat(
    question: str,
    history: Sequence[dict[str, str]],
    hits: Sequence[dict[str, Any]],
    llm: LLM,
) -> Answer:
    sources = fit_sources(to_sources(hits))
    text = normalize_citations(llm(build_chat_messages(question, history, sources)).strip())
    cited, invalid = parse_citations(text, len(sources))
    cited_sources = [s for s in sources if s.n in cited]
    abstained = "INFORMATION ABSENTE" in text.upper()
    return Answer(
        question=question,
        text=text,
        sources=sources,
        cited=cited,
        invalid_citations=invalid,
        unverified_figures=unverified_figures(text, cited_sources) if cited_sources else [],
        abstained=abstained,
        general=not cited and not abstained,
    )
