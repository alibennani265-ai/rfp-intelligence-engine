"""Étapes 2 à 4 du parcours : analyser le dossier, décider, préparer la réponse."""

from __future__ import annotations

from html import escape
from typing import Any

import pandas as pd
import streamlit as st

from rfp_engine.analysis.facts import INTERNAL_KEYS
from rfp_engine.analysis.pricing import PILOTING_LABEL
from rfp_engine.domain.n7 import FILIERES, JEH_PRICE_HT
from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiClient, ApiError
from rfp_engine.ui.report import normalize, to_markdown

SECTIONS = (
    "Décision", "Fiche du marché", "Risques", "Chiffrage", "Méthodologie", "Réponse", "Pièces",
)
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
EDIT_SUGGESTIONS = (
    "Ajoute une phase de tests et de recette avant la restitution",
    "Détaille davantage le cadrage : réunions et données à collecter",
    "Fusionne les deux phases les plus courtes",
)
PRIORITY_ICONS = {1: ":material/priority_high:", 2: ":material/arrow_upward:", 3: ":material/check_small:"}
STALLED_AFTER_S = 150


def _fact(report: dict[str, Any] | None, key: str) -> str | None:
    for fact in (report or {}).get("facts", []):
        if fact["key"] == key and fact["found"]:
            return fact["display"]
    return None


def _model_name(model: str | None) -> str:
    return (model or "—").split("/")[-1]


# ------------------------------------------------------------------ navigation entre sections


def _keep_section() -> None:
    """Un clic sur la section active la désélectionne : on la garde."""
    if st.session_state.get("section") is None:
        st.session_state["section"] = st.session_state.get("last-section", SECTIONS[0])


def _goto(section: str) -> None:
    st.session_state["section"] = section


def _next(section: str) -> None:
    """Bouton « étape suivante » en bas de chaque section."""
    following = SECTIONS[SECTIONS.index(section) + 1] if section != SECTIONS[-1] else None
    if following:
        st.write("")
        _, right = st.columns([3, 1])
        right.button(f"Suite : {following} →", key=f"wide-next-{section}", on_click=_goto, args=(following,))


# ------------------------------------------------------------------ en-tête


def _header(dossiers: list[dict[str, Any]], manifest: dict[str, Any], job: dict[str, Any], step: int) -> None:
    report = job.get("report")
    theme.topbar("Appels d'offres", manifest["name"])
    with st.container(key="head"):
        text, actions = st.columns([7, 3], vertical_alignment="bottom")
        subtitle = " · ".join(x for x in (_fact(report, "acheteur"), _fact(report, "objet")) if x)
        if not subtitle:
            method = (report or {}).get("methodology") or {}
            subtitle = method.get("title") or ("Analyse terminée" if report else "Dossier importé, analyse à lancer")
        pills = [theme.pill(theme.plural(manifest["n_documents"], "pièce"))]
        if report:
            pills.insert(0, theme.verdict_pill(report["decision"]["verdict"]))
            pills.append(theme.deadline_pill(report["decision"].get("days_left")))
            if _fact(report, "date_limite"):
                pills.append(theme.pill(f"Remise : {_fact(report, 'date_limite')}"))
        text.markdown(
            f'<div class="n7-head">{theme.avatar(manifest["name"], 52)}<div>'
            f'<h2>{escape(manifest["name"])}</h2>'
            f"<p>{escape(subtitle)}</p>"
            f'<div style="margin-top:.6rem">{"".join(pills)}</div></div></div>',
            unsafe_allow_html=True,
        )
        with actions:
            ids = [d["dossier_id"] for d in dossiers]
            names = {d["dossier_id"]: d["name"] for d in dossiers}
            chosen = st.selectbox("Changer de dossier", ids, index=ids.index(manifest["dossier_id"]),
                                  format_func=names.get, label_visibility="collapsed")
            if chosen != manifest["dossier_id"]:
                state.select(chosen)
                st.rerun()
            if st.button("Poser une question", key="wide-ask", icon=":material/forum:"):
                st.session_state["chat_context"] = manifest["dossier_id"]
                state.go("assistant")
        theme.html(theme.stepper(step))


# ------------------------------------------------------------------ analyse : lancement, progression


def _launch(client: ApiClient, dossier_id: str, again: bool = False) -> None:
    with theme.panel("launch"):
        left, right = st.columns([3, 2], gap="large", vertical_alignment="center")
        with left:
            theme.html(theme.heading("Relancer l'analyse" if again else "Lancer l'analyse d'avant-vente"))
            st.markdown(
                "L'outil lit tout le dossier et prépare :\n"
                "- la **fiche du marché**, chaque information citée avec sa pièce et sa page ;\n"
                "- les **risques CNJE et juridiques** et la façon de les parer ;\n"
                "- le **chiffrage en JEH**, l'équipe par filière et le prix ;\n"
                "- la **décision go / no-go** sur trois axes, puis les **pièces à rendre**."
            )
        with right:
            theme.html(
                f'<p class="n7-muted">Modèle : <b>{escape(_model_name(state.model()))}</b><br>'
                "Durée : 1 à 2 minutes par API, plusieurs minutes en local.</p>"
            )
            if st.button("Relancer l'analyse" if again else "Lancer l'analyse", type="primary", key="wide-launch"):
                try:
                    client.start_analysis(dossier_id, state.model())
                except ApiError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()


@st.fragment(run_every=2)
def _progress(client: ApiClient, dossier_id: str) -> None:
    job = client.analysis(dossier_id)
    if job["status"] != "running":
        st.rerun()
    progress = float(job.get("progress") or 0.0)
    with theme.panel("progress"):
        theme.html(
            theme.heading(
                "Analyse en cours",
                f"Modèle {_model_name(job.get('model'))} · {theme.duration(job.get('elapsed_s'))} écoulées · "
                "la page se met à jour toute seule",
            )
        )
        st.progress(max(progress, 0.03), text=job.get("step") or "Démarrage")
        theme.html(theme.progress_steps(progress))
        idle = job.get("idle_s") or 0
        if idle > STALLED_AFTER_S:
            st.warning(
                f"Aucune avancée depuis {theme.duration(idle)}. Le modèle met du temps à répondre : "
                "un modèle local peut prendre plusieurs minutes par étape. Si rien ne bouge, choisissez un "
                "modèle par API dans la barre latérale et relancez, ou redémarrez avec ./scripts/start.sh.",
                icon=":material/hourglass_top:",
            )


# ------------------------------------------------------------------ sections du rapport


def _decision(report: dict[str, Any]) -> None:
    decision, pricing = report["decision"], report["pricing"]
    left, right = st.columns([5, 7], gap="large")
    with left:
        theme.html(theme.verdict_card(decision))
        st.write("")
        theme.html(theme.kpis([
            (f"{pricing['total_jeh']} JEH", "Charge estimée", ""),
            (state.euros(pricing["total_ht"]), "Prix indicatif HT", "gold"),
        ]))
        st.caption(
            f"Prestation {state.euros(pricing['price_ht'])} HT + frais de structure "
            f"{state.euros(pricing['structure_fee_ht'])}. Fourchette : {pricing['jeh_low']} à "
            f"{pricing['jeh_high']} JEH."
        )
        if report.get("summary"):
            with theme.panel("summary"):
                theme.html(theme.heading("Synthèse"))
                st.write(report["summary"])
    with right:
        for i, axis in enumerate(decision["axes"]):
            with theme.panel(f"axis-{i}"):
                theme.html(theme.axis_card(axis))
    warnings = report.get("warnings", [])
    if warnings:
        with st.expander(f"Limites de l'analyse ({len(warnings)})", icon=":material/info:"):
            for warning in warnings:
                st.markdown(f"- {warning}")


def _facts(report: dict[str, Any]) -> None:
    groups: dict[str, list[dict[str, Any]]] = {}
    for fact in report["facts"]:
        if fact["key"] not in INTERNAL_KEYS:
            groups.setdefault(fact["group"], []).append(fact)
    columns = st.columns(2, gap="large")
    for i, (group, facts) in enumerate(groups.items()):
        with columns[i % 2], theme.panel(f"facts-{group}"):
            found = sum(1 for f in facts if f["found"])
            theme.html(theme.heading(GROUP_TITLES.get(group, group), f"{found} sur {len(facts)} trouvés"))
            for fact in facts:
                warn = " :orange[· chiffre à vérifier]" if fact["unverified"] else ""
                value = fact["display"] if fact["found"] else ":gray[Non trouvé dans le dossier]"
                st.markdown(f"**{fact['label']}**{warn}  \n{value}")
                where = sorted({s["location"] for s in fact["sources"]})
                if where:
                    theme.html("".join(theme.pill(w) for w in where))


def _risks(report: dict[str, Any]) -> None:
    if not report["risks"]:
        st.success("Aucune clause à risque détectée pour une Junior-Entreprise.", icon=":material/verified:")
    for i, risk in enumerate(report["risks"]):
        with theme.panel(f"risk-{i}"):
            theme.html(f"{theme.severity(risk['severity'])}<b>{escape(risk['title'])}</b>")
            st.markdown(f"{risk['why']}  \n**Parade :** {risk['mitigation']}")
            with st.expander(f"Extraits du dossier ({len(risk['evidence'])})"):
                for ev in risk["evidence"]:
                    theme.html(theme.excerpt(ev["location"], ev["excerpt"]))
    st.caption("Détection par règles sur l'ensemble du dossier : chaque risque renvoie à la pièce et à la page.")


def _pricing(report: dict[str, Any]) -> None:
    pricing = report["pricing"]
    consultants = pricing.get("consultants") or sum(pricing["team"].values())
    theme.html(
        theme.kpis(
            [
                (f"{pricing['total_jeh']} JEH", f"Charge ({pricing['jeh_low']} à {pricing['jeh_high']})", ""),
                (state.euros(pricing["price_ht"]), "Prestation HT", ""),
                (state.euros(pricing["total_ht"]), "Total HT, frais de structure compris", "gold"),
                (f"{pricing['weeks']:g} sem." if pricing.get("weeks") else "—", "Délai", ""),
                (str(consultants or "—"), "Intervenants", ""),
            ]
        )
    )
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
        rows.append({"Tâche": PILOTING_LABEL, "Complexité": "forfait", "Filière": "Chef de projet",
                     "JEH": pricing["piloting_jeh"], "Montant HT": state.euros(pricing["piloting_jeh"] * JEH_PRICE_HT)})
    with theme.panel("packages"):
        theme.html(theme.heading("Découpage de la mission", "Une ligne par tâche du cahier des charges"))
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.info("Les tâches n'ont pas pu être identifiées dans le cahier des charges.")
    left, right = st.columns(2, gap="large")
    with left, theme.panel("team"):
        theme.html(theme.heading("Équipe proposée"))
        for code, count in pricing["team"].items():
            filiere = FILIERES.get(code)
            st.markdown(f"**{count} × {code}** · {filiere.profil if filiere else ''}")
    with right, theme.panel("method"):
        theme.html(theme.heading("Comment c'est calculé"))
        st.markdown(
            "Le modèle liste les tâches et leur complexité ; le reste est calculé comme dans les devis N7 : "
            "simple 1 JEH, moyenne 2, complexe 4, plus 1 JEH de cadrage et 1 JEH de rapport final et "
            f"restitution. 1 JEH = {JEH_PRICE_HT} € HT ≈ 15 h d'un intervenant ; frais de structure de 5 %."
        )
        for note in pricing["notes"]:
            st.caption(note)


def _discussion(client: ApiClient, dossier_id: str, report: dict[str, Any]) -> None:
    """Retouches de la méthodologie en discutant avec l'IA ; la version précédente reste récupérable."""
    with theme.panel("method-chat"):
        theme.html(theme.heading(
            "Retravailler avec l'IA",
            f"Modèle {_model_name(state.chat_model())} · demandez une modification, la méthodologie se met à jour",
        ))
        for turn in report.get("methodology_chat", [])[-6:]:
            avatar = ":material/person:" if turn["role"] == "user" else theme.ICON
            with st.chat_message(turn["role"], avatar=avatar):
                st.markdown(turn["text"])
        pending = None
        if not report.get("methodology_chat"):
            columns = st.columns(len(EDIT_SUGGESTIONS))
            for i, (column, suggestion) in enumerate(zip(columns, EDIT_SUGGESTIONS, strict=True)):
                if column.button(suggestion, key=f"card-edit-{i}", icon=":material/edit:"):
                    pending = suggestion
        instruction = st.chat_input("Ex. : passe le calage à 3 JEH, ajoute des points sur la sécurité…",
                                    key="method-chat-input") or pending
        if report.get("methodology_undo") and st.button("Annuler la dernière modification", key="method-undo",
                                                        icon=":material/undo:", type="tertiary"):
            try:
                client.undo_methodology(dossier_id)
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.rerun()
        if instruction:
            with st.spinner("L'IA retravaille la méthodologie…"):
                try:
                    client.edit_methodology(dossier_id, instruction, state.chat_model())
                except ApiError as exc:
                    st.error(f"Modification non appliquée : {exc}")
                    return
            st.rerun()


def _methodology(client: ApiClient, manifest: dict[str, Any], report: dict[str, Any]) -> None:
    method = report.get("methodology")
    if not method:
        st.info("La méthodologie est proposée par l'analyse : relancez-la pour l'obtenir.", icon=":material/route:")
        _launch(client, manifest["dossier_id"], again=True)
        return
    with theme.panel("method-head"):
        theme.html(
            f'<div class="n7-eyebrow">Méthodologie proposée</div>'
            f'<div class="n7-head"><div><h2>{escape(method["title"])}</h2>'
            f"<p>{escape(method['summary'])}</p></div></div>"
        )
        theme.html(
            theme.pill(f"{method['jeh']} JEH", "gold")
            + theme.pill(f"{method['weeks']} semaines, kick-off et closing compris")
            + theme.pill(theme.plural(method["consultants"], "intervenant"))
        )
        st.write("")
        st.write(method["context"])
    _discussion(client, manifest["dossier_id"], report)
    several = len(method["milestones"]) > 1
    for i, milestone in enumerate(method["milestones"], start=1):
        if several:
            st.write("")
            theme.html(theme.heading(f"Milestone {i} : {milestone['title']}", f"{milestone['jeh']} JEH"))
        for phase in milestone["phases"]:
            with theme.panel(f"method-phase-{phase['number']}"):
                weeks = phase["weeks"]
                span = f"semaine {weeks[0]}" if len(weeks) == 1 else f"semaines {weeks[0]} à {weeks[-1]}"
                theme.html(theme.heading(f"Phase {phase['number']} · {phase['title']}", f"{phase['jeh']} JEH · {span}"))
                theme.html("".join(theme.method_item(item) for item in phase["items"]))
    left, right = st.columns(2, gap="large")
    with left, theme.panel("method-deliverables"):
        theme.html(theme.heading("Livrables"))
        st.write(method["deliverables"])
    with right, theme.panel("method-assumptions"):
        theme.html(theme.heading("Hypothèses à faire valider"))
        for assumption in method["assumptions"] or ["Aucune hypothèse particulière."]:
            st.markdown(f"- {assumption}")
    if method.get("warnings"):
        with st.expander(f"Points à vérifier ({len(method['warnings'])})", icon=":material/info:"):
            for warning in method["warnings"]:
                st.markdown(f"- {warning}")


def _response(manifest: dict[str, Any], report: dict[str, Any]) -> None:
    left, right = st.columns([7, 5], gap="large")
    with left, theme.panel("recommendations"):
        theme.html(theme.heading("Recommandations", "Par ordre de priorité"))
        for rec in report["recommendations"]:
            icon = PRIORITY_ICONS.get(rec["priority"], ":material/check_small:")
            st.markdown(f"{icon} **{rec['category']}** · {rec['text']}")
    with right:
        with theme.panel("checklist"):
            theme.html(theme.heading("Pièces à rendre", "Cochez au fur et à mesure"))
            for i, item in enumerate(report["checklist"]):
                st.checkbox(item["piece"], key=f"check-{report['dossier_id']}-{i}", help=item["origin"])
        with theme.panel("export"):
            theme.html(theme.heading("Partager le dossier d'avant-vente"))
            st.download_button(
                "Télécharger (.md)",
                to_markdown(manifest, report),
                file_name=f"avant-vente-{manifest['dossier_id']}.md",
                mime="text/markdown",
                key="wide-export",
                icon=":material/download:",
            )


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
    with theme.panel("pieces"):
        theme.html(theme.heading("Pièces du dossier", theme.plural(len(rows), "pièce") + " lue"
                                 + ("s" if len(rows) > 1 else "")))
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with st.expander("Supprimer ce dossier", icon=":material/delete:"):
        confirm = st.checkbox("Je confirme la suppression des pièces et de l'index", key="confirm-delete")
        if st.button("Supprimer définitivement", disabled=not confirm, key="delete"):
            client.delete_dossier(manifest["dossier_id"])
            state.select(None)
            state.go("dashboard")


def _report(client: ApiClient, manifest: dict[str, Any], report: dict[str, Any], section: str) -> None:
    if report["legacy"]:
        st.warning("Ce rapport vient d'une version précédente de l'analyse : relancez-la pour le nouveau chiffrage.",
                   icon=":material/update:")
    if section == "Décision":
        _decision(report)
    elif section == "Fiche du marché":
        _facts(report)
    elif section == "Risques":
        _risks(report)
    elif section == "Chiffrage":
        _pricing(report)
    elif section == "Méthodologie":
        _methodology(client, manifest, report)
    elif section == "Réponse":
        _response(manifest, report)
    else:
        _pieces(client, manifest)
        with st.expander("Relancer l'analyse", icon=":material/refresh:"):
            _launch(client, manifest["dossier_id"], again=True)
    _next(section)


# ------------------------------------------------------------------ page


def render() -> None:
    client = state.api()
    dossiers = client.dossiers()
    if not dossiers:
        theme.topbar("Appels d'offres", "Analyse et décision")
        theme.html(theme.page_title("Analyse et décision", "Aucun dossier pour l'instant : commencez par l'import."))
        if st.button("Importer un appel d'offres", type="primary", key="wide-empty-new"):
            state.go("upload")
        return
    ids = [d["dossier_id"] for d in dossiers]
    selected = state.dossier_id() if state.dossier_id() in ids else ids[0]
    state.select(selected)
    manifest = client.dossier(selected)
    job = client.analysis(selected)
    report = normalize(job["report"]) if job.get("report") else None
    job["report"] = report
    running = job["status"] == "running"

    st.session_state.setdefault("section", SECTIONS[0])
    section = st.session_state["section"] or SECTIONS[0]
    step = 1 if running or not report else 3 if section in SECTIONS[4:] else 2
    _header(dossiers, manifest, job, step)

    if running:
        _progress(client, selected)
        return
    if job["status"] == "error":
        st.error(f"L'analyse a échoué : {job.get('error')}", icon=":material/error:")
    if not report:
        _launch(client, selected, again=job["status"] == "error")
        _pieces(client, manifest)
        return
    section = st.segmented_control("Section", SECTIONS, key="section", on_change=_keep_section,
                                   label_visibility="collapsed") or SECTIONS[0]
    st.session_state["last-section"] = section
    st.write("")
    _report(client, manifest, report, section)
