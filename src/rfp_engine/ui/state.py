"""État partagé de l'interface : client d'API, dossier courant, modèle choisi, pages."""

from __future__ import annotations

import os
from typing import Any

import streamlit as st

from rfp_engine.ui.client import ApiClient

PAGES: dict[str, Any] = {}  # renseigné par app.main (st.Page), pour st.switch_page


@st.cache_resource
def api() -> ApiClient:
    return ApiClient(os.getenv("API_URL", "http://127.0.0.1:8000"))


def dossier_id() -> str | None:
    return st.session_state.get("dossier_id")


def select(dossier: str | None) -> None:
    st.session_state["dossier_id"] = dossier


def model() -> str | None:
    """Modèle de l'analyse d'avant-vente."""
    return st.session_state.get("model")


def chat_model() -> str | None:
    """Modèle de l'assistant et des retouches de la méthodologie."""
    return st.session_state.get("chat_model") or model()


def go(page: str) -> None:
    if page in PAGES:
        st.switch_page(PAGES[page])


def euros(value: float) -> str:
    return f"{value:,.0f} €".replace(",", " ")
