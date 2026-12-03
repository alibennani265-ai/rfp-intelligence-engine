"""Tableau de bord : le mode d'emploi, les indicateurs et tous les appels d'offres en cartes."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from rfp_engine.ui import state, theme

SORTS = ("Date limite", "Nom (A-Z)", "Score")
GUIDE = [
    ("Importer", "Déposez le PDF ou le zip du dossier de consultation."),
    ("Analyser", "Fiche du marché, risques CNJE, chiffrage en JEH : 1 à 2 minutes."),
    ("Décider", "GO, GO sous conditions ou NO-GO, avec les raisons et les sources."),
    ("Préparer la réponse", "Pièces à rendre, recommandations, questions à l'assistant."),
]


def _sort(dossiers: list[dict[str, Any]], order: str) -> list[dict[str, Any]]:
    if order == "Nom (A-Z)":
        return sorted(dossiers, key=lambda d: d["name"].lower())
    if order == "Score":
        return sorted(dossiers, key=lambda d: -(d.get("score") or -1))
    return sorted(dossiers, key=lambda d: (d.get("days_left") is None, d.get("days_left") or 0))


def _open(dossier_id: str, page: str) -> None:
    state.select(dossier_id)
    if page == "assistant":
        st.session_state["chat_context"] = dossier_id
    state.go(page)


def _card(dossier: dict[str, Any]) -> None:
    did = dossier["dossier_id"]
    with theme.panel(f"card-{did}"):
        objet = (dossier.get("objet") or "").strip() or theme.plural(dossier.get("n_documents", 0), "pièce")
        if dossier.get("verdict"):
            status = f"Analysé · score {dossier.get('score')}/100"
        else:
            status = "Analyse à lancer"
        theme.html(
            f"{theme.tile(dossier['name'])}"
            f'<div class="n7-card-title">{escape(dossier["name"])}</div>'
            f'<div class="n7-card-sub">{escape(objet)}</div>'
            f'<div class="n7-center">{theme.verdict_pill(dossier.get("verdict"))}'
            f'{theme.deadline_pill(dossier.get("days_left"))}</div>'
            f'<div class="n7-card-status">{escape(status)}</div><hr class="n7-hr">'
        )
        label = "Ouvrir le dossier" if dossier.get("verdict") else "Lancer l'analyse"
        if st.button(label, key=f"card-open-{did}", type="primary"):
            _open(did, "analysis")
        if st.button("Poser une question", key=f"card-chat-{did}"):
            _open(did, "assistant")


def _empty() -> None:
    with theme.panel("welcome"):
        theme.html(
            '<div class="n7-hero"><h2>Analysez votre premier appel d\'offres</h2>'
            "<p>Un dossier de consultation suffit : l'outil le lit, prépare la décision et le dossier d'avant-vente.</p>"
            "</div>"
        )
        theme.html(theme.guide(GUIDE))
        st.write("")
        _, center, _ = st.columns([2, 2, 2])
        if center.button("Importer un appel d'offres", type="primary", key="wide-empty-new"):
            state.go("upload")


def render() -> None:
    dossiers = state.api().dossiers()
    analysed = [d for d in dossiers if d.get("verdict")]
    title, action = st.columns([7, 3], vertical_alignment="center")
    title.markdown(
        theme.page_title(
            "Appels d'offres",
            f"{theme.plural(len(dossiers), 'dossier')} · {theme.plural(len(analysed), 'analyse')} terminée"
            f"{'s' if len(analysed) > 1 else ''}",
            eyebrow="N7 Consulting · pôle commercial",
        ),
        unsafe_allow_html=True,
    )
    if action.button("+ Nouvel appel d'offres", type="primary", key="wide-new-dossier"):
        state.go("upload")
    if not dossiers:
        _empty()
        return

    counts = {v: sum(1 for d in analysed if d["verdict"] == v) for v in ("GO", "GO sous conditions", "NO-GO")}
    upcoming = [d["days_left"] for d in dossiers if d.get("days_left") is not None and d["days_left"] >= 0]
    theme.html(
        theme.kpis(
            [
                (str(len(dossiers)), "Dossiers", ""),
                (str(counts["GO"]), "GO", "go"),
                (str(counts["GO sous conditions"]), "GO sous conditions", "cond"),
                (str(counts["NO-GO"]), "NO-GO", "nogo"),
                (f"J-{min(upcoming)}" if upcoming else "—", "Prochaine remise", "gold"),
            ]
        )
    )
    with st.expander("Comment ça marche ?", icon=":material/help:"):
        theme.html(theme.guide(GUIDE))

    search, sort = st.columns([7, 3], vertical_alignment="center")
    query = search.text_input("Rechercher", placeholder="Rechercher un appel d'offres…", label_visibility="collapsed")
    order = sort.selectbox("Trier", SORTS, label_visibility="collapsed")
    shown = _sort([d for d in dossiers if query.lower() in f"{d['name']} {d.get('objet') or ''}".lower()], order)
    if not shown:
        st.info("Aucun dossier ne correspond à cette recherche.")
    for start in range(0, len(shown), 4):
        columns = st.columns(4, gap="medium")
        for column, dossier in zip(columns, shown[start : start + 4], strict=False):
            with column:
                _card(dossier)
