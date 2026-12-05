"""Tableau de bord : les indicateurs et tous les appels d'offres dans un tableau, comme le CRM."""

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
    ("Préparer la réponse", "Méthodologie, pièces à rendre, questions à l'assistant."),
]
FILTERS = {  # libellé du filtre -> verdict retenu (None : à analyser)
    "Tous": ...,
    "GO": "GO",
    "Sous conditions": "GO sous conditions",
    "NO-GO": "NO-GO",
    "À analyser": None,
}
COLUMNS = [4.4, 1.7, 0.9, 1.4, 0.9, 1.7]
HEADERS = ("Dossier", "Décision", "Score", "Remise", "Pièces", "")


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


def _matches(dossier: dict[str, Any], label: str) -> bool:
    wanted = FILTERS[label]
    return wanted is ... or dossier.get("verdict") == wanted


def _row(dossier: dict[str, Any]) -> None:
    did = dossier["dossier_id"]
    objet = (dossier.get("objet") or "").strip() or "Analyse à lancer"
    days = dossier.get("days_left")
    deadline = theme.deadline_pill(days) if days is not None else '<span class="n7-cell muted">—</span>'
    with st.container(key=f"row-{did}"):
        cells = st.columns(COLUMNS, vertical_alignment="center")
        cells[0].markdown(
            f'<div class="n7-cell-name">{theme.avatar(dossier["name"])}<span><b>{escape(dossier["name"])}</b>'
            f"<small>{escape(objet)}</small></span></div>",
            unsafe_allow_html=True,
        )
        cells[1].markdown(theme.verdict_pill(dossier.get("verdict")), unsafe_allow_html=True)
        score = f"{dossier['score']}/100" if dossier.get("score") is not None else "—"
        cells[2].markdown(f'<span class="n7-cell">{score}</span>', unsafe_allow_html=True)
        cells[3].markdown(deadline, unsafe_allow_html=True)
        cells[4].markdown(f'<span class="n7-cell">{dossier.get("n_documents", 0)}</span>', unsafe_allow_html=True)
        with cells[5]:
            left, right = st.columns(2)
            if left.button("Ouvrir", key=f"card-open-{did}", type="tertiary"):
                _open(did, "analysis")
            if right.button("Questions", key=f"card-chat-{did}", type="tertiary"):
                _open(did, "assistant")


def _empty() -> None:
    with theme.panel("welcome"):
        theme.html(
            '<div class="n7-hero"><h2>Analysez votre premier appel d\'offres</h2>'
            "<p>Un dossier de consultation suffit : l'outil le lit, prépare la décision et la réponse.</p></div>"
        )
        theme.html(theme.guide(GUIDE))
        st.write("")
        if st.button("Importer un appel d'offres", type="primary", key="empty-new"):
            state.go("upload")


def render() -> None:
    dossiers = state.api().dossiers()
    analysed = [d for d in dossiers if d.get("verdict")]
    theme.topbar("Appels d'offres", "Tableau de bord")
    title, action = st.columns([7, 3], vertical_alignment="center")
    title.markdown(
        theme.page_title(
            "Appels d'offres",
            f"{theme.plural(len(dossiers), 'dossier')} · {theme.plural(len(analysed), 'analyse')} terminée"
            f"{'s' if len(analysed) > 1 else ''}",
        ),
        unsafe_allow_html=True,
    )
    with action:
        _, button = st.columns([1, 2])
        if button.button("Nouvel appel d'offres", type="primary", key="wide-new-dossier", icon=":material/add:"):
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

    labels = {label: f"{label} ({sum(_matches(d, label) for d in dossiers)})" for label in FILTERS}
    filters, search, sort = st.columns([5.2, 2.8, 1.6], vertical_alignment="center")
    chosen = filters.pills("Filtrer", list(FILTERS), default="Tous", format_func=labels.get,
                           label_visibility="collapsed", key="dash-filter") or "Tous"
    query = search.text_input("Rechercher", placeholder="Nom ou objet…", label_visibility="collapsed")
    order = sort.selectbox("Trier", SORTS, label_visibility="collapsed")
    shown = _sort(
        [d for d in dossiers
         if _matches(d, chosen) and query.lower() in f"{d['name']} {d.get('objet') or ''}".lower()],
        order,
    )

    st.write("")
    header = st.columns(COLUMNS)
    for column, label in zip(header, HEADERS, strict=True):
        column.markdown(f'<div class="n7-th">{label}</div>', unsafe_allow_html=True)
    if not shown:
        st.caption("Aucun dossier ne correspond.")
    for dossier in shown:
        _row(dossier)
