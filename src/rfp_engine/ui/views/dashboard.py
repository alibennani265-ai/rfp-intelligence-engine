"""Tableau de bord : tous les appels d'offres, en cartes, avec leur décision et leur échéance."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from rfp_engine.ui import state, theme

SORTS = ("Date limite", "Nom (A-Z)", "Score")


def _sort(dossiers: list[dict[str, Any]], order: str) -> list[dict[str, Any]]:
    if order == "Nom (A-Z)":
        return sorted(dossiers, key=lambda d: d["name"].lower())
    if order == "Score":
        return sorted(dossiers, key=lambda d: -(d.get("score") or -1))
    return sorted(dossiers, key=lambda d: (d.get("days_left") is None, d.get("days_left") or 0))


def _card(dossier: dict[str, Any]) -> None:
    did = dossier["dossier_id"]
    with st.container(border=True):
        st.markdown(theme.tile(dossier["name"]), unsafe_allow_html=True)
        st.markdown(f'<div class="n7-card-title">{escape(dossier["name"])}</div>', unsafe_allow_html=True)
        objet = (dossier.get("objet") or "").strip()
        sub = f"{objet[:90]}…" if len(objet) > 90 else objet or f"{dossier.get('n_documents', 0)} pièces"
        st.markdown(f'<div class="n7-card-sub">{escape(sub)}</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="n7-center">{theme.verdict_pill(dossier.get("verdict"))}'
            f'{theme.deadline_pill(dossier.get("days_left"))}</div><hr class="n7-hr">',
            unsafe_allow_html=True,
        )
        if st.button("Voir l'analyse", key=f"card-open-{did}"):
            state.select(did)
            state.go("analysis")
        if st.button("Poser une question", key=f"gold-card-chat-{did}"):
            state.select(did)
            st.session_state["chat_context"] = did
            state.go("assistant")


def render() -> None:
    client = state.api()
    dossiers = client.dossiers()
    analysed = [d for d in dossiers if d.get("verdict")]
    st.markdown(
        theme.page_title("Appels d'offres", f"{len(dossiers)} dossiers enregistrés · {len(analysed)} analysés"),
        unsafe_allow_html=True,
    )
    search, sort, action = st.columns([5, 2.2, 2.3], vertical_alignment="center")
    query = search.text_input("Rechercher", placeholder="Rechercher un appel d'offres…", label_visibility="collapsed")
    order = sort.selectbox("Trier", SORTS, label_visibility="collapsed")
    if action.button("+ Nouvel appel d'offres", type="primary", key="new-dossier"):
        state.go("upload")

    counts = {v: sum(1 for d in analysed if d["verdict"] == v) for v in ("GO", "GO sous conditions", "NO-GO")}
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Dossiers", len(dossiers))
    k2.metric("GO", counts["GO"])
    k3.metric("GO sous conditions", counts["GO sous conditions"])
    k4.metric("NO-GO", counts["NO-GO"])

    shown = [d for d in dossiers if query.lower() in f"{d['name']} {d.get('objet') or ''}".lower()]
    st.markdown(f'<p class="n7-count"><b>{len(shown)}</b> appels d\'offres</p>', unsafe_allow_html=True)
    if not dossiers:
        st.info("Aucun dossier pour l'instant : importez votre premier appel d'offres.")
        return
    shown = _sort(shown, order)
    for start in range(0, len(shown), 4):
        columns = st.columns(4, gap="medium")
        for column, dossier in zip(columns, shown[start : start + 4], strict=False):
            with column:
                _card(dossier)
