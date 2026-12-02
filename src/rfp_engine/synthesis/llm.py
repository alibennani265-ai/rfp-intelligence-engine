"""Client LLM (LiteLLM : Ollama en local par défaut, tout fournisseur compatible sinon)."""

from __future__ import annotations

from rfp_engine.synthesis.answering import LLM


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
        response = completion(
            model=model,
            messages=messages,
            temperature=temperature,
            timeout=timeout_s,
            max_tokens=limit,
            num_retries=3,  # limites par minute des offres gratuites (Groq, Gemini…)
            **kwargs,
        )
        return response.choices[0].message.content or ""

    return call
