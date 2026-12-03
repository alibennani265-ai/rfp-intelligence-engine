"""Interface Streamlit de N7 Consulting : appels d'offres, analyse d'avant-vente, assistant IA.

    ./scripts/start.sh                   (lance l'API puis l'interface)
"""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiError
from rfp_engine.ui.views import analysis, assistant, dashboard, settings, upload


def _model_picker() -> None:
    """Choix du modèle, commun à toutes les pages ; le premier modèle par API est proposé d'office."""
    try:
        models = [m for m in state.api().models() if m["available"]]
    except ApiError:
        return
    if not models:
        return
    ids = [m["id"] for m in models]
    by_id = {m["id"]: m for m in models}
    default = next((i for i, m in enumerate(models) if not m["local"]), 0)
    if st.session_state.get("model") not in ids:
        st.session_state.pop("model", None)
    with st.sidebar:
        theme.html('<div class="n7-side-label">Modèle d\'IA</div>')
        chosen = st.selectbox("Modèle d'IA", ids, index=default, format_func=lambda i: by_id[i]["label"],
                              key="model", label_visibility="collapsed")
        st.caption("Local : hors ligne, plusieurs minutes par analyse." if by_id[chosen]["local"]
                   else "Par API : une analyse en 1 à 2 minutes.")


def _current_dossier(dossiers: list[dict[str, Any]]) -> None:
    current = next((d for d in dossiers if d["dossier_id"] == state.dossier_id()), None)
    if current is None:
        return
    status = current.get("verdict") or "analyse à lancer"
    with st.sidebar:
        theme.html(
            '<div class="n7-side-label">Dossier en cours</div>'
            f'<div class="n7-side-card"><b>{escape(current["name"])}</b><span>{escape(status)}</span></div>'
        )


def main() -> None:
    st.set_page_config(page_title="N7 Consulting · Appels d'offres", page_icon=theme.ICON, layout="wide")
    theme.html(theme.CSS)
    st.logo(theme.LOGO, icon_image=theme.ICON, size="large")

    state.PAGES.update(
        dashboard=st.Page(dashboard.render, title="Tableau de bord", icon=":material/dashboard:",
                          url_path="tableau-de-bord", default=True),
        upload=st.Page(upload.render, title="Importer un dossier", icon=":material/upload_file:",
                       url_path="nouveau"),
        analysis=st.Page(analysis.render, title="Analyse et décision", icon=":material/insights:",
                         url_path="analyse"),
        assistant=st.Page(assistant.render, title="Assistant IA", icon=":material/forum:", url_path="assistant"),
        settings=st.Page(settings.render, title="Paramètres", icon=":material/settings:", url_path="parametres"),
    )
    page = st.navigation(
        {
            "Pilotage": [state.PAGES["dashboard"]],
            "Appel d'offres": [state.PAGES["upload"], state.PAGES["analysis"], state.PAGES["assistant"]],
            "Réglages": [state.PAGES["settings"]],
        }
    )
    try:
        state.api().health()
        dossiers = state.api().dossiers()
    except ApiError as exc:
        st.error(f"{exc} L'API ne répond pas : relancez `./scripts/start.sh` dans le Terminal.")
        return
    _current_dossier(dossiers)
    _model_picker()
    try:
        page.run()
    except ApiError as exc:
        st.error(str(exc))
