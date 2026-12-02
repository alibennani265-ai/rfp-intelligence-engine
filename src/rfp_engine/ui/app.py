"""Interface Streamlit : déposer un appel d'offres, décider go / no-go, préparer la réponse.

    uv run streamlit run app.py          (l'API doit tourner : make run-api)
"""

from __future__ import annotations

import os
from html import escape
from typing import Any

import pandas as pd
import streamlit as st

from rfp_engine.analysis.facts import INTERNAL_KEYS
from rfp_engine.domain.n7 import FILIERES, JEH_PRICE_HT
from rfp_engine.ui import theme
from rfp_engine.ui.client import ApiClient, ApiError
from rfp_engine.ui.report import to_markdown

ACCEPTED_TYPES = ["pdf", "zip", "docx", "doc", "xlsx", "xlsm", "txt", "md"]
SUGGESTIONS = (
    "Quels sont les critères de jugement et leur pondération ?",
    "Quelle est la date limite de remise des offres ?",
    "Quelles pièces faut-il fournir ?",
    "Quelles sont les pénalités de retard ?",
)
STATUS_LABELS = {
    "ok": "Lue",
    "partial": "Lue en partie",
    "empty": "Vide ou scannée",
    "unsupported": "Format non lu",
    "duplicate": "Doublon",
}
SEVERITY_ICONS = {"bloquant": "⛔", "majeur": "⚠️", "mineur": "ℹ️"}


@st.cache_resource
def api() -> ApiClient:
    return ApiClient(os.getenv("API_URL", "http://127.0.0.1:8000"))


def euros(value: float | int) -> str:
    return f"{value:,.0f} €".replace(",", " ")


# ----------------------------------------------------------------- barre latérale


def sidebar(client: ApiClient) -> tuple[str | None, str | None]:
    with st.sidebar:
        st.markdown(theme.brand(), unsafe_allow_html=True)
        try:
            client.health()
            dossiers = client.dossiers()
            models = client.models()
        except ApiError as exc:
            st.error(f"{exc} Lancez l'API : `make run-api`.")
            return None, None

        with st.expander("Nouvel appel d'offres", expanded=not dossiers, icon="➕"):
            files = st.file_uploader(
                "Pièces du dossier ou archive .zip",
                type=ACCEPTED_TYPES,
                accept_multiple_files=True,
                help="RC, CCTP, CCAP, DPGF, Q&R… ou le zip complet du DCE.",
            )
            name = st.text_input("Nom du dossier", placeholder="ex. Étude hydraulique Dampierre")
            if st.button("Importer le dossier", type="primary", disabled=not files):
                title = name.strip() or files[0].name.rsplit(".", 1)[0]
                with st.spinner("Lecture, classement et indexation des pièces…"):
                    try:
                        manifest = client.create_dossier(title, [(f.name, f.getvalue()) for f in files])
                    except ApiError as exc:
                        st.error(str(exc))
                        manifest = None
                if manifest:
                    st.session_state["dossier_id"] = manifest["dossier_id"]
                    st.rerun()

        selected = None
        if dossiers:
            ids = [d["dossier_id"] for d in dossiers]
            names = {d["dossier_id"]: d["name"] for d in dossiers}
            current = st.session_state.get("dossier_id")
            selected = st.radio(
                "Dossiers",
                ids,
                index=ids.index(current) if current in ids else 0,
                format_func=lambda i: names.get(i, i),
            )
            st.session_state["dossier_id"] = selected

        st.divider()
        available = [m for m in models if m["available"]]
        labels = {m["id"]: m["label"] for m in available}
        model = st.selectbox("Modèle d'IA", list(labels), format_func=labels.get) if available else None
        locked = [m["label"] for m in models if not m["available"]]
        if locked:
            st.caption(f"Indisponible sans clé d'API dans `.env` : {', '.join(locked)}.")
        st.caption("Le modèle local garde tout sur cette machine.")
    return selected, model


# --------------------------------------------------------------------- en-tête


def fact_value(report: dict[str, Any] | None, key: str) -> str | None:
    if not report:
        return None
    for fact in report["facts"]:
        if fact["key"] == key and fact["found"]:
            return fact["display"]
    return None


def header(manifest: dict[str, Any], report: dict[str, Any] | None) -> None:
    chips = [f"{manifest['n_documents']} pièces", f"{manifest['n_chunks']} extraits indexés"]
    deadline = fact_value(report, "date_limite")
    if deadline:
        chips.append(f"Remise : {deadline}")
    if report and report["decision"].get("days_left") is not None:
        chips.append(f"J-{report['decision']['days_left']}")
    subtitle = fact_value(report, "objet") or "Dossier importé : lancez l'analyse d'avant-vente."
    buyer = fact_value(report, "acheteur")
    if buyer:
        subtitle = f"{buyer} · {subtitle}"
    st.markdown(theme.hero(manifest["name"], subtitle, chips), unsafe_allow_html=True)


# -------------------------------------------------------------------- analyse


@st.fragment(run_every=3)
def analysis_progress(client: ApiClient, dossier_id: str) -> None:
    state = client.analysis(dossier_id)
    if state["status"] == "running":
        st.progress(float(state.get("progress") or 0.0), text=f"Analyse en cours : {state.get('step')}…")
        st.caption(f"Modèle : {state.get('model')}. Avec un modèle local, comptez plusieurs minutes.")
    else:
        st.rerun()


def launch_button(client: ApiClient, dossier_id: str, model: str | None, label: str) -> None:
    if st.button(label, type="primary", key=f"launch-{label}"):
        try:
            client.start_analysis(dossier_id, model)
        except ApiError as exc:
            st.error(str(exc))
        else:
            st.rerun()


def tab_decision(report: dict[str, Any]) -> None:
    decision = report["decision"]
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.markdown(theme.verdict(decision), unsafe_allow_html=True)
        if report.get("summary"):
            st.markdown(f'<div class="n7-card">{escape(report["summary"])}</div>', unsafe_allow_html=True)
        pricing = report["pricing"]
        a, b, c = st.columns(3)
        a.metric("Charge", f"{pricing['total_jeh']} JEH")
        b.metric("Prix indicatif", euros(pricing["price_ht"]))
        c.metric("Intervenants", pricing.get("consultants") or "—")
    with right:
        for axis in decision["axes"]:
            st.markdown(theme.axis(axis), unsafe_allow_html=True)
    for warning in report.get("warnings", []):
        st.caption(f"ℹ️ {warning}")


def tab_facts(report: dict[str, Any]) -> None:
    groups: dict[str, list[dict[str, Any]]] = {}
    for fact in report["facts"]:
        groups.setdefault(fact["group"], []).append(fact)
    titles = {
        "identite": "Identité du marché", "calendrier": "Dates clés", "criteres": "Critères de jugement",
        "execution": "Exécution", "financier": "Prix et paiement", "pieces": "Pièces à fournir",
    }
    columns = st.columns(2, gap="large")
    for i, (group, facts) in enumerate(groups.items()):
        with columns[i % 2]:
            st.markdown(f"#### {titles.get(group, group)}")
            for fact in facts:
                if fact["key"] in INTERNAL_KEYS:
                    continue  # versions chiffrées réservées au calcul
                where = sorted({s["location"] for s in fact["sources"]})
                warn = " ⚠️ chiffre à vérifier" if fact["unverified"] else ""
                value = fact["display"] if fact["found"] else "_Non trouvé dans le dossier_"
                st.markdown(f"**{fact['label']}**{warn}  \n{value}")
                if where:
                    st.markdown(theme.chips(where), unsafe_allow_html=True)


def tab_risks(report: dict[str, Any]) -> None:
    if not report["risks"]:
        st.success("Aucune clause à risque détectée pour une Junior-Entreprise.")
    for risk in report["risks"]:
        with st.container(border=True):
            st.markdown(
                f"{theme.severity(risk['severity'])}<b>{escape(risk['title'])}</b>", unsafe_allow_html=True
            )
            st.markdown(f"{risk['why']}  \n**Parade :** {risk['mitigation']}")
            with st.expander(f"Voir les extraits ({len(risk['evidence'])})"):
                for ev in risk["evidence"]:
                    st.markdown(theme.excerpt(ev["location"], ev["excerpt"]), unsafe_allow_html=True)
    st.caption("Détection par règles sur tout le dossier : chaque risque renvoie à la pièce et à la page.")


def tab_pricing(report: dict[str, Any]) -> None:
    pricing = report["pricing"]
    a, b, c, d = st.columns(4)
    a.metric("Charge", f"{pricing['total_jeh']} JEH")
    b.metric("Prix HT", euros(pricing["price_ht"]))
    c.metric("Délai", f"{pricing['weeks']:g} sem." if pricing.get("weeks") else "—")
    d.metric("Intervenants", pricing.get("consultants") or "—")
    if pricing["packages"]:
        table = pd.DataFrame(
            [
                {
                    "Lot de travail": p["title"],
                    "Filière": p["filiere"],
                    "JEH": p["jeh"],
                    "Montant HT": euros(p["jeh"] * JEH_PRICE_HT),
                    "Source": " ; ".join(p["sources"]),
                }
                for p in pricing["packages"]
            ]
        )
        st.dataframe(table, hide_index=True)
    else:
        st.info("Le découpage de la mission n'a pas pu être estimé à partir du dossier.")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("#### Équipe proposée")
        for code, count in pricing["team"].items():
            filiere = FILIERES.get(code)
            detail = f" : {filiere.profil}" if filiere else ""
            st.markdown(f"- **{count} × {code}**{detail}")
    with right:
        st.markdown("#### Filières concernées")
        for match in report["filieres"][:3]:
            st.markdown(f"- **{match['code']}** · {', '.join(match['keywords'])}")
    for note in pricing["notes"]:
        st.caption(note)
    st.caption(
        f"Base N7 : 1 JEH = {JEH_PRICE_HT} € HT ≈ 15 h de travail d'un intervenant sur une semaine. "
        "Estimation à valider par le chef de projet."
    )


def tab_response(manifest: dict[str, Any], report: dict[str, Any]) -> None:
    left, right = st.columns([7, 5], gap="large")
    with left:
        st.markdown("#### Recommandations")
        for rec in report["recommendations"]:
            icon = {1: "🔴", 2: "🟠"}.get(rec["priority"], "⚪")
            st.markdown(f"{icon} **{rec['category']}** · {rec['text']}")
    with right:
        st.markdown("#### Pièces à rendre")
        for i, item in enumerate(report["checklist"]):
            st.checkbox(item["piece"], key=f"check-{report['dossier_id']}-{i}", help=item["origin"])
        st.download_button(
            "Télécharger le dossier d'avant-vente (.md)",
            to_markdown(manifest, report),
            file_name=f"avant-vente-{report['dossier_id']}.md",
            mime="text/markdown",
        )


def render_answer(answer: dict[str, Any]) -> None:
    st.markdown(answer["text"])
    if answer["abstained"]:
        st.caption("Information absente du dossier.")
    elif answer["grounded"]:
        st.caption("✅ Réponse citée et chiffres retrouvés dans les sources.")
    else:
        problems = []
        if answer["unverified_figures"]:
            problems.append(f"chiffres absents des sources : {', '.join(answer['unverified_figures'])}")
        if answer["invalid_citations"]:
            problems.append("citations invalides")
        if not answer["cited"]:
            problems.append("aucune source citée")
        st.caption("⚠️ À vérifier : " + " ; ".join(problems))
    cited = [s for s in answer["sources"] if s["n"] in answer["cited"]] or answer["sources"][:3]
    with st.expander(f"Sources ({len(cited)})"):
        for source in cited:
            st.markdown(theme.excerpt(f"[{source['n']}] {source['location']} · {source['section']}", source["text"]),
                        unsafe_allow_html=True)


def tab_questions(client: ApiClient, dossier_id: str, model: str | None) -> None:
    history: list[dict[str, Any]] = st.session_state.setdefault(f"chat-{dossier_id}", [])
    st.caption("Réponses citées (pièce et page) ; chaque chiffre est vérifié dans les extraits.")
    cols = st.columns(len(SUGGESTIONS))
    clicked = None
    for col, suggestion in zip(cols, SUGGESTIONS, strict=True):
        if col.button(suggestion, key=f"sugg-{dossier_id}-{suggestion}"):
            clicked = suggestion
    for turn in history:
        with st.chat_message("user"):
            st.markdown(turn["question"])
        with st.chat_message("assistant", avatar="🔴"):
            render_answer(turn["answer"])
    question = st.chat_input("Posez une question sur ce dossier…", key=f"chat-input-{dossier_id}") or clicked
    if question:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant", avatar="🔴"), st.spinner("Recherche dans le dossier…"):
            try:
                answer = client.ask(dossier_id, question, model)
            except ApiError as exc:
                st.error(str(exc))
                return
        history.append({"question": question, "answer": answer})
        st.rerun()


def tab_pieces(client: ApiClient, manifest: dict[str, Any]) -> None:
    table = pd.DataFrame(
        [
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
    )
    st.dataframe(table, hide_index=True)
    with st.expander("Supprimer ce dossier"):
        confirm = st.checkbox("Je confirme la suppression des pièces et de l'index", key="confirm-delete")
        if st.button("Supprimer définitivement", disabled=not confirm):
            client.delete_dossier(manifest["dossier_id"])
            st.session_state.pop("dossier_id", None)
            st.rerun()


# ------------------------------------------------------------------------ page


def dossier_page(client: ApiClient, dossier_id: str, model: str | None) -> None:
    manifest = client.dossier(dossier_id)
    state = client.analysis(dossier_id)
    report = state.get("report")
    header(manifest, report)

    if state["status"] == "running":
        analysis_progress(client, dossier_id)
    elif state["status"] == "error":
        st.error(f"L'analyse a échoué : {state.get('error')}")
    if not report and state["status"] != "running":
        st.markdown(
            '<div class="n7-card"><h4>Analyse d\'avant-vente</h4>Fiche du marché citée, risques CNJE et '
            "juridiques, chiffrage en JEH, équipe proposée, décision go / no-go et pièces à rendre.</div>",
            unsafe_allow_html=True,
        )
        launch_button(client, dossier_id, model, "Lancer l'analyse")

    tabs = st.tabs(["Décision", "Fiche du marché", "Risques", "Chiffrage et équipe", "Réponse à préparer",
                    "Questions", "Pièces"])
    if report:
        with tabs[0]:
            tab_decision(report)
            if state["status"] != "running":
                launch_button(client, dossier_id, model, "Relancer l'analyse")
        with tabs[1]:
            tab_facts(report)
        with tabs[2]:
            tab_risks(report)
        with tabs[3]:
            tab_pricing(report)
        with tabs[4]:
            tab_response(manifest, report)
    else:
        for tab in tabs[:5]:
            with tab:
                st.info("Disponible après l'analyse d'avant-vente.")
    with tabs[5]:
        tab_questions(client, dossier_id, model)
    with tabs[6]:
        tab_pieces(client, manifest)


def welcome() -> None:
    st.markdown(
        theme.hero(
            "Analyse d'appels d'offres",
            "Déposez un dossier de consultation (PDF, Word, Excel ou zip) pour obtenir une décision "
            "go / no-go argumentée et un dossier d'avant-vente.",
            ["Réponses citées", "Risques CNJE", "Chiffrage en JEH", "Modèle local"],
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        "1. **Importez** le dossier depuis la barre latérale : les pièces sont lues et classées.\n"
        "2. **Lancez l'analyse** : fiche du marché, risques, chiffrage, décision.\n"
        "3. **Posez vos questions** : chaque réponse renvoie à la pièce et à la page."
    )


def main() -> None:
    st.set_page_config(page_title="N7 Consulting · Appels d'offres", page_icon="🔴", layout="wide")
    st.markdown(theme.CSS, unsafe_allow_html=True)
    client = api()
    dossier_id, model = sidebar(client)
    if not dossier_id:
        welcome()
        return
    try:
        dossier_page(client, dossier_id, model)
    except ApiError as exc:
        st.error(str(exc))
