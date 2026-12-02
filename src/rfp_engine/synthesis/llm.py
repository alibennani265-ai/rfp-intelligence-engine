"""Client LLM (LiteLLM : Ollama en local par défaut, Groq, Mistral… par API)."""

from __future__ import annotations

import time
from collections.abc import Callable

from loguru import logger

from rfp_engine.synthesis.answering import LLM

# Erreurs passagères (quota par minute des offres gratuites, coupure réseau) : on réessaie.
TRANSIENT_ERRORS = frozenset(
    {
        "RateLimitError",
        "Timeout",
        "APITimeoutError",
        "APIConnectionError",
        "InternalServerError",
        "ServiceUnavailableError",
    }
)
RETRY_DELAYS_S = (2.0, 6.0, 15.0)


class LLMError(RuntimeError):
    """Le modèle n'a pas pu répondre (message lisible pour l'interface)."""


def with_retries(call: Callable[[], str], delays: tuple[float, ...] = RETRY_DELAYS_S) -> str:
    """Réessaie les erreurs passagères avec une attente croissante, échoue vite sinon."""
    for attempt in range(len(delays) + 1):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - classées par nom pour ne pas dépendre de LiteLLM
            name = type(exc).__name__
            if name not in TRANSIENT_ERRORS or attempt == len(delays):
                raise LLMError(f"{name} : {str(exc)[:300]}") from exc
            logger.warning(f"{name}, nouvel essai dans {delays[attempt]:g} s")
            time.sleep(delays[attempt])
    raise LLMError("Aucune réponse du modèle")  # pragma: no cover


def litellm_chat(
    model: str,
    api_base: str | None = None,
    timeout_s: int = 180,
    temperature: float = 0.0,
    context_tokens: int = 8192,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> LLM:
    """Ollama tronque silencieusement au-delà de sa fenêtre par défaut (2 à 4 k tokens) :
    la fenêtre est fixée explicitement pour que les extraits tiennent dans le prompt.

    La longueur de la réponse est toujours bornée : en mode JSON, un modèle local peut
    sinon produire des blancs jusqu'à remplir la fenêtre (plus de dix minutes par appel)."""
    limit = max_tokens or (700 if json_mode else 500)

    def call(messages: list[dict[str, str]]) -> str:
        from litellm import completion

        kwargs: dict[str, object] = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if model.startswith("ollama"):
            kwargs["num_ctx"] = context_tokens
            if api_base:
                kwargs["api_base"] = api_base

        def once() -> str:
            response = completion(
                model=model,
                messages=messages,
                temperature=temperature,
                timeout=timeout_s,
                max_tokens=limit,
                **kwargs,
            )
            return response.choices[0].message.content or ""

        return with_retries(once)

    return call
