"""Interface Streamlit de N7 Consulting : appels d'offres, analyse d'avant-vente, assistant IA.

    uv run streamlit run app.py          (l'API doit tourner : make run-api)
"""

from __future__ import annotations

import streamlit as st

from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiError
from rfp_engine.ui.views import analysis, assistant, dashboard, settings, upload


def _model_picker() -> None:
    """Choix du modèle, commun à toutes les pages (bas de la barre latérale)."""
    try:
        models = [m for m in state.api().models() if m["available"]]
    except ApiError:
        return
    labels = {m["id"]: m["label"] for m in models}
    with st.sidebar:
        st.markdown("**Modèle d'IA**")
        st.selectbox("Modèle d'IA", list(labels), format_func=labels.get, key="model",
                     label_visibility="collapsed")


def main() -> None:
    st.set_page_config(page_title="N7 Consulting · Appels d'offres", page_icon=theme.ICON, layout="wide")
    st.markdown(theme.CSS, unsafe_allow_html=True)
    st.logo(theme.LOGO, icon_image=theme.ICON, size="large")

    state.PAGES.update(
        dashboard=st.Page(dashboard.render, title="Tableau de bord", icon=":material/dashboard:",
                          url_path="tableau-de-bord", default=True),
        upload=st.Page(upload.render, title="Nouvel appel d'offres", icon=":material/upload_file:",
                       url_path="nouveau"),
        analysis=st.Page(analysis.render, title="Analyse d'avant-vente", icon=":material/insights:",
                         url_path="analyse"),
        assistant=st.Page(assistant.render, title="Assistant IA", icon=":material/forum:", url_path="assistant"),
        settings=st.Page(settings.render, title="Paramètres", icon=":material/settings:", url_path="parametres"),
    )
    page = st.navigation(
        {
            "Pilotage": [state.PAGES["dashboard"]],
            "Appels d'offres": [state.PAGES["upload"], state.PAGES["analysis"], state.PAGES["assistant"]],
            "Réglages": [state.PAGES["settings"]],
        }
    )
    try:
        state.api().health()
    except ApiError as exc:
        st.error(f"{exc} Lancez l'API dans un terminal : `make run-api`.")
        return
    _model_picker()
    try:
        page.run()
    except ApiError as exc:
        st.error(str(exc))
