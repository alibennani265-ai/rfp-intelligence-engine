"""Import d'un nouvel appel d'offres (pièces isolées ou archive zip du DCE)."""

from __future__ import annotations

import streamlit as st

from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiError

ACCEPTED_TYPES = ["pdf", "zip", "docx", "doc", "xlsx", "xlsm", "txt", "md"]


def render() -> None:
    st.markdown(
        theme.page_title(
            "Nouvel appel d'offres",
            "Déposez le dossier de consultation : les pièces sont lues, classées et indexées.",
        ),
        unsafe_allow_html=True,
    )
    main, side = st.columns([7, 4], gap="large")
    with main, st.container(border=True):
        files = st.file_uploader(
            "Pièces du dossier ou archive .zip",
            type=ACCEPTED_TYPES,
            accept_multiple_files=True,
            help="RC, CCTP, CCAP, AE, DPGF, Q&R, avenants… ou le zip complet du DCE.",
        )
        name = st.text_input("Nom du dossier", placeholder="ex. Étude hydraulique Dampierre")
        analyse = st.toggle("Lancer l'analyse d'avant-vente dès l'import", value=True)
        if st.button("Importer le dossier", type="primary", disabled=not files, key="import"):
            title = name.strip() or files[0].name.rsplit(".", 1)[0]
            client = state.api()
            with st.spinner("Lecture, classement et indexation des pièces…"):
                try:
                    manifest = client.create_dossier(title, [(f.name, f.getvalue()) for f in files])
                    if analyse:
                        client.start_analysis(manifest["dossier_id"], state.model())
                except ApiError as exc:
                    st.error(str(exc))
                    return
            state.select(manifest["dossier_id"])
            state.go("analysis")
    with side, st.container(border=True):
        st.markdown("#### Ce que lit l'outil")
        st.markdown(
            "- **PDF**, y compris scannés (OCR)\n"
            "- **Word** (.docx, .doc) et **Excel** (.xlsx)\n"
            "- **Archives .zip**, même imbriquées\n\n"
            "Chaque pièce est reconnue (règlement, cahiers des clauses, bordereau de prix, "
            "questions/réponses, avenants…). Une Q&R ou un avenant l'emporte sur le règlement initial."
        )
