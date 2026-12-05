"""Étape 1 du parcours : importer un appel d'offres (pièces isolées ou archive zip du DCE)."""

from __future__ import annotations

import streamlit as st

from rfp_engine.ui import state, theme
from rfp_engine.ui.client import ApiError

ACCEPTED_TYPES = ["pdf", "zip", "docx", "doc", "xlsx", "xlsm", "txt", "md"]


def _import(files: list, name: str, analyse: bool) -> None:
    title = name.strip() or files[0].name.rsplit(".", 1)[0]
    client = state.api()
    with st.status("Import du dossier…", expanded=True) as status:
        st.write(f"Lecture, classement et indexation de {theme.plural(len(files), 'fichier')}…")
        try:
            manifest = client.create_dossier(title, [(f.name, f.getvalue()) for f in files])
            st.write(f"{theme.plural(manifest['n_documents'], 'pièce')} lue{'s' if manifest['n_documents'] > 1 else ''}"
                     f", {manifest['n_chunks']} extraits indexés.")
            if analyse:
                client.start_analysis(manifest["dossier_id"], state.model())
                st.write("Analyse d'avant-vente lancée.")
        except ApiError as exc:
            status.update(label="Import impossible", state="error")
            st.error(str(exc))
            return
        status.update(label="Dossier importé", state="complete")
    state.select(manifest["dossier_id"])
    state.go("analysis")


def render() -> None:
    theme.topbar("Appels d'offres", "Importer un dossier")
    theme.html(
        theme.page_title(
            "Importer un appel d'offres",
            "Déposez le dossier de consultation : chaque pièce est lue, reconnue et indexée.",
            eyebrow="Étape 1 sur 4",
        )
    )
    theme.html(theme.stepper(0))
    main, side = st.columns([7, 4], gap="large")
    with main, theme.panel("upload"):
        theme.html(theme.heading("Pièces du dossier", "PDF, Word, Excel ou l'archive .zip complète du DCE."))
        files = st.file_uploader(
            "Pièces du dossier ou archive .zip",
            type=ACCEPTED_TYPES,
            accept_multiple_files=True,
            label_visibility="collapsed",
        )
        placeholder = files[0].name.rsplit(".", 1)[0] if files else "ex. Étude hydraulique Dampierre"
        name = st.text_input("Nom du dossier (facultatif)", placeholder=placeholder)
        go, only = st.columns([3, 2])
        if go.button("Importer et analyser", type="primary", disabled=not files, key="wide-import-analyse"):
            _import(files, name, analyse=True)
        if only.button("Importer sans analyser", disabled=not files, key="wide-import-only"):
            _import(files, name, analyse=False)
    with side:
        with theme.panel("upload-reads"):
            theme.html(theme.heading("Ce que l'outil sait lire"))
            st.markdown(
                "- **PDF**, y compris scannés\n"
                "- **Word** (.docx, .doc) et **Excel** (.xlsx)\n"
                "- **Archives .zip**, même imbriquées\n\n"
                "Chaque pièce est reconnue : règlement, CCTP, CCAP, bordereau de prix, questions-réponses, "
                "avenants. Une réponse de l'acheteur ou un avenant l'emporte sur le règlement initial."
            )
        with theme.panel("upload-next"):
            theme.html(theme.heading("Et ensuite ?"))
            st.markdown(
                "L'analyse démarre seule et dure **1 à 2 minutes** avec un modèle par API "
                "(plusieurs minutes en local). Vous arrivez ensuite sur la **décision go / no-go**, "
                "puis sur le **dossier de réponse** à préparer."
            )
