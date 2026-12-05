"""Paramètres : modèles d'IA disponibles, profil N7 utilisé pour le chiffrage, état du service."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from rfp_engine.domain import n7
from rfp_engine.ui import state, theme


def render() -> None:
    client = state.api()
    theme.masthead("Paramètres", "Modèles d'IA, profil N7 utilisé pour le chiffrage et état du service.",
                   crumbs=("Réglages", "Paramètres"))
    theme.html('<div class="n7-under"></div>')
    left, right = st.columns(2, gap="large")
    with left, theme.panel("models"):
        theme.html(theme.heading("Modèles d'IA"))
        for model in client.models():
            icon = ":material/check_circle:" if model["available"] else ":material/lock:"
            kind = "local, rien ne sort de la machine" if model["local"] else "par API"
            st.markdown(f"{icon} **{model['label']}** · {kind}")
        st.caption(
            "Pour un modèle bien plus fort et rapide, gratuit : créez une clé sur console.groq.com, puis "
            "ajoutez dans le fichier .env `API_LLM_MODEL=groq/openai/gpt-oss-120b` et "
            "`GROQ_API_KEY=…`, et relancez l'API."
        )
    with right, theme.panel("service"):
        theme.html(theme.heading("Service"))
        health = client.health()
        st.markdown(
            f"**Version** {health['version']} · **Dossiers** {health['dossiers']}  \n"
            f"**Recherche** {health['embedding_model']} + {health.get('reranker_model') or 'sans reranker'}  \n"
            f"**OCR des pages scannées** {'actif' if health['ocr'] else 'inactif (installer tesseract)'}"
        )
    st.write("")
    with theme.panel("profile"):
        theme.html(theme.heading("Profil N7 utilisé pour le chiffrage"))
        a, b, c = st.columns(3)
        a.metric("Prix du JEH", f"{n7.JEH_PRICE_HT} € HT")
        b.metric("Charge d'un JEH", f"≈ {n7.HOURS_PER_JEH} h / semaine")
        c.metric("Équipe maximale conseillée", f"{n7.MAX_CONSULTANTS} intervenants")
        st.dataframe(
            pd.DataFrame([{"Filière": f.code, "Nom": f.nom, "Profil": f.profil} for f in n7.FILIERES.values()]),
            hide_index=True,
            width="stretch",
        )
