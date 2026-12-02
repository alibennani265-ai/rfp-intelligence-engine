"""Assistant IA : conversation libre, sur un dossier, sur N7 ou en général."""

from __future__ import annotations

from typing import Any

import streamlit as st

from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiError

NO_CONTEXT = "__aucun__"
SUGGESTIONS_DOSSIER = (
    "Quels sont les critères de jugement et leur pondération ?",
    "Quelles pièces faut-il rendre, et lesquelles sont à signer ?",
    "Quels points devrions-nous clarifier avec l'acheteur ?",
    "Propose un plan de mémoire technique adapté à ce dossier.",
)
SUGGESTIONS_GENERAL = (
    "Quelles filières de N7 pour une étude de simulation hydraulique ?",
    "Comment structurer un mémoire technique convaincant ?",
    "Qu'est-ce qu'une Junior-Entreprise ne peut pas accepter dans un contrat ?",
    "Comment chiffrer une étude en JEH ?",
)


def _status(answer: dict[str, Any]) -> str:
    if answer.get("abstained"):
        return ":material/search_off: Information absente des documents"
    if answer.get("general"):
        return ":material/lightbulb: Connaissance générale, sans source du dossier"
    if answer.get("grounded"):
        return ":material/verified: Réponse sourcée, chiffres vérifiés"
    problems = []
    if answer.get("unverified_figures"):
        problems.append(f"chiffres absents des sources ({', '.join(answer['unverified_figures'])})")
    if answer.get("invalid_citations"):
        problems.append("citations invalides")
    return ":material/warning: À vérifier : " + " ; ".join(problems or ["sources incomplètes"])


def _render_answer(answer: dict[str, Any]) -> None:
    st.markdown(answer["text"])
    st.caption(_status(answer))
    cited = [s for s in answer.get("sources", []) if s["n"] in answer.get("cited", [])]
    if cited:
        with st.expander(f"Sources ({len(cited)})"):
            for source in cited:
                where = f"[{source['n']}] {source['location']}" + (f" · {source['section']}" if source["section"] else "")
                st.markdown(theme.excerpt(where, source["text"]), unsafe_allow_html=True)


def _sidebar_context(dossiers: list[dict[str, Any]]) -> str | None:
    options = [NO_CONTEXT] + [d["dossier_id"] for d in dossiers]
    names = {NO_CONTEXT: "Aucun dossier (questions générales)"} | {d["dossier_id"]: d["name"] for d in dossiers}
    wanted = st.session_state.get("chat_context", state.dossier_id())
    with st.sidebar:
        st.markdown("**Contexte de la conversation**")
        context = st.selectbox(
            "Dossier", options, index=options.index(wanted) if wanted in options else 0,
            format_func=names.get, label_visibility="collapsed",
        )
        if st.button("Nouvelle conversation", key="new-chat"):
            st.session_state.pop(f"chat-{context}", None)
            st.rerun()
    st.session_state["chat_context"] = context
    return None if context == NO_CONTEXT else context


def render() -> None:
    client = state.api()
    dossiers = client.dossiers()
    dossier = _sidebar_context(dossiers)
    key = f"chat-{dossier or NO_CONTEXT}"
    history: list[dict[str, Any]] = st.session_state.setdefault(key, [])
    name = next((d["name"] for d in dossiers if d["dossier_id"] == dossier), None)

    pending = None
    if not history:
        st.markdown(
            f'<div class="n7-hero"><h2>Comment puis-je vous aider ?</h2>'
            f"<p>{'Dossier : ' + name if name else 'Questions générales, sur N7 ou sur la commande publique'}"
            " · réponses sourcées quand elles viennent des documents</p></div>",
            unsafe_allow_html=True,
        )
        suggestions = SUGGESTIONS_DOSSIER if dossier else SUGGESTIONS_GENERAL
        columns = st.columns(2, gap="medium")
        for i, suggestion in enumerate(suggestions):
            if columns[i % 2].button(suggestion, key=f"card-sugg-{i}"):
                pending = suggestion
    else:
        st.markdown(theme.page_title("Assistant IA", f"Contexte : {name or 'questions générales'}"),
                    unsafe_allow_html=True)

    for turn in history:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(turn["question"])
        with st.chat_message("assistant", avatar=theme.ICON):
            _render_answer(turn["answer"])

    question = st.chat_input("Écrivez votre question…") or pending
    if not question:
        return
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(question)
    with st.chat_message("assistant", avatar=theme.ICON), st.spinner("Recherche dans les documents…"):
        payload = []
        for turn in history[-3:]:
            payload += [{"role": "user", "content": turn["question"]},
                        {"role": "assistant", "content": turn["answer"]["text"]}]
        try:
            answer = client.chat(question, payload, dossier, state.model())
        except ApiError as exc:
            st.error(str(exc))
            return
    history.append({"question": question, "answer": answer})
    st.rerun()
