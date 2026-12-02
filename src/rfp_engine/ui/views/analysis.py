"""Analyse d'un dossier : décision, fiche citée, risques, chiffrage, réponse à préparer, pièces."""

from __future__ import annotations

from html import escape
from typing import Any

import pandas as pd
import streamlit as st

from rfp_engine.analysis.facts import INTERNAL_KEYS
from rfp_engine.domain.n7 import FILIERES, JEH_PRICE_HT
from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiClient, ApiError
from rfp_engine.ui.report import normalize, to_markdown

GROUP_TITLES = {
    "identite": "Identité du marché",
    "calendrier": "Dates clés",
    "criteres": "Critères de jugement",
    "execution": "Exécution",
    "financier": "Prix et paiement",
    "pieces": "Pièces à fournir",
}
STATUS_LABELS = {
    "ok": "Lue",
    "partial": "Lue en partie",
    "empty": "Vide ou scannée",
    "unsupported": "Format non lu",
    "duplicate": "Doublon",
}
PRIORITY_ICONS = {1: ":material/priority_high:", 2: ":material/arrow_upward:", 3: ":material/check_small:"}


def _fact(report: dict[str, Any] | None, key: str) -> str | None:
    for fact in (report or {}).get("facts", []):
        if fact["key"] == key and fact["found"]:
            return fact["display"]
    return None


@st.fragment(run_every=3)
def _progress(client: ApiClient, dossier_id: str) -> None:
    job = client.analysis(dossier_id)
    if job["status"] != "running":
        st.rerun()
    with st.container(border=True):
        st.progress(float(job.get("progress") or 0.0), text=f"Analyse en cours · {job.get('step')}")
        st.caption(f"Modèle : {job.get('model')}. Avec un modèle local, comptez plusieurs minutes ; "
                   "avec Groq, moins d'une minute.")


def _header(client: ApiClient, manifest: dict[str, Any], job: dict[str, Any]) -> None:
    report = job.get("report")
    with st.container(border=True):
        tile, text, actions = st.columns([1.1, 6, 3], vertical_alignment="center")
        tile.markdown(theme.tile(manifest["name"], small=True), unsafe_allow_html=True)
        subtitle = " · ".join(x for x in (_fact(report, "acheteur"), _fact(report, "objet")) if x)
        pills = [theme.pill(f"{manifest['n_documents']} pièces")]
        if report:
            pills.insert(0, theme.verdict_pill(report["decision"]["verdict"]))
            pills.append(theme.deadline_pill(report["decision"].get("days_left")))
            if _fact(report, "date_limite"):
                pills.append(theme.pill(f"Remise : {_fact(report, 'date_limite')}"))
        text.markdown(
            f'<div class="n7-head"><div><h2>{escape(manifest["name"])}</h2>'
            f"<p>{escape(subtitle or 'Analyse non lancée')}</p>"
            f'<div style="margin-top:.5rem">{"".join(pills)}</div></div></div>',
            unsafe_allow_html=True,
        )
        with actions:
            running = job["status"] == "running"
            label = "Relancer l'analyse" if report else "Lancer l'analyse"
            if st.button(label, key="gold-launch", disabled=running):
                try:
                    client.start_analysis(manifest["dossier_id"], state.model())
                except ApiError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
            if st.button("Poser une question", key="ask-dossier"):
                st.session_state["chat_context"] = manifest["dossier_id"]
                state.go("assistant")
            if report:
                st.download_button(
                    "Exporter (.md)",
                    to_markdown(manifest, report),
                    file_name=f"avant-vente-{manifest['dossier_id']}.md",
                    mime="text/markdown",
                )


def _decision(report: dict[str, Any]) -> None:
    decision, pricing = report["decision"], report["pricing"]
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.markdown(theme.verdict_card(decision), unsafe_allow_html=True)
        a, b = st.columns(2)
        a.metric("Charge estimée", f"{pricing['total_jeh']} JEH")
        b.metric("Prix indicatif", state.euros(pricing["price_ht"]))
        st.caption(
            f"Fourchette : {pricing['jeh_low']} à {pricing['jeh_high']} JEH, soit "
            f"{state.euros(pricing['price_low_ht'])} à {state.euros(pricing['price_high_ht'])} HT."
        )
        if report.get("summary"):
            with st.container(border=True):
                st.markdown("#### Synthèse")
                st.write(report["summary"])
    with right:
        for axis in decision["axes"]:
            with st.container(border=True):
                st.markdown(theme.axis_card(axis), unsafe_allow_html=True)
    for warning in report.get("warnings", []):
        st.caption(f":material/info: {warning}")


def _facts(report: dict[str, Any]) -> None:
    groups: dict[str, list[dict[str, Any]]] = {}
    for fact in report["facts"]:
        if fact["key"] not in INTERNAL_KEYS:
            groups.setdefault(fact["group"], []).append(fact)
    columns = st.columns(2, gap="large")
    for i, (group, facts) in enumerate(groups.items()):
        with columns[i % 2], st.container(border=True):
            st.markdown(f"#### {GROUP_TITLES.get(group, group)}")
            for fact in facts:
                warn = " :orange[· chiffre à vérifier]" if fact["unverified"] else ""
                value = fact["display"] if fact["found"] else ":gray[Non trouvé dans le dossier]"
                st.markdown(f"**{fact['label']}**{warn}  \n{value}")
                where = sorted({s["location"] for s in fact["sources"]})
                if where:
                    st.markdown("".join(theme.pill(w) for w in where), unsafe_allow_html=True)


def _risks(report: dict[str, Any]) -> None:
    if not report["risks"]:
        st.success("Aucune clause à risque détectée pour une Junior-Entreprise.", icon=":material/verified:")
    for risk in report["risks"]:
        with st.container(border=True):
            st.markdown(f"{theme.severity(risk['severity'])}<b>{escape(risk['title'])}</b>", unsafe_allow_html=True)
            st.markdown(f"{risk['why']}  \n**Parade :** {risk['mitigation']}")
            with st.expander(f"Extraits du dossier ({len(risk['evidence'])})"):
                for ev in risk["evidence"]:
                    st.markdown(theme.excerpt(ev["location"], ev["excerpt"]), unsafe_allow_html=True)
    st.caption("Détection par règles sur l'ensemble du dossier : chaque risque renvoie à la pièce et à la page.")


def _pricing(report: dict[str, Any]) -> None:
    pricing = report["pricing"]
    a, b, c, d = st.columns(4)
    a.metric("Charge", f"{pricing['total_jeh']} JEH", help=f"Fourchette {pricing['jeh_low']}–{pricing['jeh_high']} JEH")
    b.metric("Prix HT", state.euros(pricing["price_ht"]),
             help=f"{state.euros(pricing['price_low_ht'])} à {state.euros(pricing['price_high_ht'])}")
    c.metric("Délai", f"{pricing['weeks']:g} sem." if pricing.get("weeks") else "—")
    d.metric("Intervenants", pricing.get("consultants") or sum(pricing["team"].values()) or "—")
    rows = [
        {
            "Tâche": p["title"],
            "Complexité": p["complexity"],
            "Filière": p["filiere"],
            "JEH": p["jeh"],
            "Montant HT": state.euros(p["jeh"] * JEH_PRICE_HT),
        }
        for p in pricing["packages"]
    ]
    if pricing["piloting_jeh"]:
        rows.append({"Tâche": "Pilotage, rédaction et restitutions", "Complexité": "20 %", "Filière": "Chef de projet",
                     "JEH": pricing["piloting_jeh"], "Montant HT": state.euros(pricing["piloting_jeh"] * JEH_PRICE_HT)})
    with st.container(border=True):
        st.markdown("#### Découpage de la mission")
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        else:
            st.info("Les tâches n'ont pas pu être identifiées dans le cahier des charges.")
    left, right = st.columns(2, gap="large")
    with left, st.container(border=True):
        st.markdown("#### Équipe proposée")
        for code, count in pricing["team"].items():
            filiere = FILIERES.get(code)
            st.markdown(f"**{count} × {code}** · {filiere.profil if filiere else ''}")
    with right, st.container(border=True):
        st.markdown("#### Comment c'est calculé")
        st.markdown(
            f"Le modèle liste les tâches et leur complexité ; le reste est calculé : simple 1 JEH, "
            f"moyenne 2, complexe 4, pilotage 20 %, 1 JEH = {JEH_PRICE_HT} € HT ≈ 15 h d'un intervenant."
        )
        for note in pricing["notes"]:
            st.caption(note)


def _response(report: dict[str, Any]) -> None:
    left, right = st.columns([7, 5], gap="large")
    with left, st.container(border=True):
        st.markdown("#### Recommandations")
        for rec in report["recommendations"]:
            icon = PRIORITY_ICONS.get(rec["priority"], ":material/check_small:")
            st.markdown(f"{icon} **{rec['category']}** · {rec['text']}")
    with right, st.container(border=True):
        st.markdown("#### Pièces à rendre")
        for i, item in enumerate(report["checklist"]):
            st.checkbox(item["piece"], key=f"check-{report['dossier_id']}-{i}", help=item["origin"])


def _pieces(client: ApiClient, manifest: dict[str, Any]) -> None:
    rows = [
        {
            "Pièce": d["relative_path"],
            "Type": d["type_label"],
            "Lecture": STATUS_LABELS.get(d["status"], d["status"]),
            "Pages": d["pages"],
            "Extraits": d["chunks"],
            "À remplir": "Oui" if d["candidate_form"] else "",
            "Remarques": " ; ".join(d["warnings"]),
        }
        for d in manifest["documents"]
    ]
    with st.container(border=True):
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    with st.expander("Supprimer ce dossier"):
        confirm = st.checkbox("Je confirme la suppression des pièces et de l'index", key="confirm-delete")
        if st.button("Supprimer définitivement", disabled=not confirm, key="delete"):
            client.delete_dossier(manifest["dossier_id"])
            state.select(None)
            state.go("dashboard")


def render() -> None:
    client = state.api()
    dossiers = client.dossiers()
    if not dossiers:
        st.markdown(theme.page_title("Analyse", "Aucun dossier pour l'instant."), unsafe_allow_html=True)
        if st.button("+ Nouvel appel d'offres", type="primary", key="empty-new"):
            state.go("upload")
        return
    ids = [d["dossier_id"] for d in dossiers]
    names = {d["dossier_id"]: d["name"] for d in dossiers}
    current = state.dossier_id() if state.dossier_id() in ids else ids[0]
    title, picker = st.columns([6, 3], vertical_alignment="bottom")
    title.markdown(theme.page_title("Analyse d'avant-vente", "Décision go / no-go et dossier de réponse"),
                   unsafe_allow_html=True)
    selected = picker.selectbox("Dossier", ids, index=ids.index(current), format_func=names.get)
    state.select(selected)

    manifest = client.dossier(selected)
    job = client.analysis(selected)
    report = normalize(job["report"]) if job.get("report") else None
    job["report"] = report
    _header(client, manifest, job)
    if job["status"] == "running":
        _progress(client, selected)
    elif job["status"] == "error":
        st.error(f"L'analyse a échoué : {job.get('error')}")

    if report and report["legacy"]:
        st.warning("Ce rapport vient d'une version précédente de l'analyse : relancez-la pour le nouveau chiffrage.",
                   icon=":material/update:")
    tabs = st.tabs(["Décision", "Fiche du marché", "Risques", "Chiffrage et équipe", "Réponse à préparer", "Pièces"])
    if report:
        with tabs[0]:
            _decision(report)
        with tabs[1]:
            _facts(report)
        with tabs[2]:
            _risks(report)
        with tabs[3]:
            _pricing(report)
        with tabs[4]:
            _response(report)
    else:
        for tab in tabs[:5]:
            with tab:
                st.info("Disponible une fois l'analyse terminée.", icon=":material/hourglass_top:")
    with tabs[5]:
        _pieces(client, manifest)
