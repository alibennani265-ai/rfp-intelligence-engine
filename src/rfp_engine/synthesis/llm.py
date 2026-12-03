"""Client LLM (LiteLLM : Ollama en local par défaut, Groq, Mistral… par API)."""

from __future__ import annotations

import re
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
RETRY_DELAYS_S = (2.0, 6.0, 15.0, 30.0)
MAX_WAIT_S = 60.0
_RETRY_AFTER = re.compile(r"try again in (?:(\d+)m)?([\d.]+)(ms|s)", re.IGNORECASE)


def retry_after(message: str) -> float | None:
    """Délai demandé par le fournisseur (« Please try again in 7.66s », « 1m2.5s », « 450ms »)."""
    match = _RETRY_AFTER.search(message)
    if not match:
        return None
    minutes, value, unit = match.groups()
    seconds = float(value) / 1000 if unit.lower() == "ms" else float(value)
    return min(MAX_WAIT_S, seconds + 60 * int(minutes or 0) + 0.5)


class LLMError(RuntimeError):
    """Le modèle n'a pas pu répondre (message lisible pour l'interface)."""


def with_retries(call: Callable[[], str], delays: tuple[float, ...] = RETRY_DELAYS_S) -> str:
    """Réessaie les erreurs passagères avec une attente croissante, échoue vite sinon."""
    for attempt in range(len(delays) + 1):
        try:
            return call()
        except Exception as exc:  # classées par nom : pas de dépendance aux classes de LiteLLM
            name = type(exc).__name__
            if name not in TRANSIENT_ERRORS or attempt == len(delays):
                raise LLMError(f"{name} : {str(exc)[:300]}") from exc
            wait = retry_after(str(exc)) or delays[attempt]
            logger.warning(f"{name}, nouvel essai dans {wait:g} s")
            time.sleep(wait)
    raise LLMError("Aucune réponse du modèle")  # pragma: no cover


REASONING_MODELS = ("gpt-oss", "nemotron")  # modèles qui réfléchissent avant de répondre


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
    local = model.startswith("ollama")
    reasoning = any(name in model for name in REASONING_MODELS)
    # Un modèle par API est rapide : on lui laisse de la marge, d'autant que les modèles qui
    # raisonnent (GPT-OSS, Nemotron) consomment une partie du budget avant d'écrire leur réponse.
    limit = max_tokens or ((700 if json_mode else 500) if local else (4000 if json_mode else 2500))

    def call(messages: list[dict[str, str]]) -> str:
        from litellm import completion

        kwargs: dict[str, object] = {}
        if local:
            kwargs["num_ctx"] = context_tokens
            if api_base:
                kwargs["api_base"] = api_base
        else:
            kwargs["drop_params"] = True  # paramètre non géré par un fournisseur : ignoré
            if reasoning:
                kwargs["reasoning_effort"] = "low"  # réflexion courte : extraction, pas énigme

        def once(json_format: bool) -> str:
            extra = {"response_format": {"type": "json_object"}} if json_format else {}
            response = completion(
                model=model,
                messages=messages,
                temperature=temperature,
                timeout=timeout_s,
                max_tokens=limit,
                **kwargs,
                **extra,
            )
            return response.choices[0].message.content or ""

        started = time.monotonic()
        logger.info(f"Appel {model} ({'JSON' if json_mode else 'texte'}, {sum(len(m['content']) for m in messages)} car.)")
        try:
            reply = with_retries(lambda: once(json_mode))
            logger.info(f"Réponse {model} en {time.monotonic() - started:.1f} s ({len(reply)} car.)")
            return reply
        except LLMError as exc:
            # Groq rejette toute la réponse si le JSON généré est imparfait : on redemande sans
            # contrainte de format, l'appelant extrait le JSON de façon tolérante.
            if json_mode and "validate json" in str(exc).lower():
                logger.warning("JSON refusé par le fournisseur, nouvel essai sans contrainte de format")
                return with_retries(lambda: once(False))
            raise

    return call
