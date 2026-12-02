from datetime import date

import pytest

from rfp_engine.ingestion.doc_types import (
    DocType,
    classify,
    date_from_filename,
    is_candidate_form,
    precedence,
)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("0_RC_PNRHVC_2026_marche_etude_hydraulique_Dampierre.pdf", DocType.RC),
        ("1_AE_PNRHVC_2026_marche_etude_hydraulique_Dampierre.pdf", DocType.AE),
        ("2_CCAP_PNRHVC_2026_marche_etude_hydraulique_Dampierre.pdf", DocType.CCAP),
        ("3_CCTP_PNRHVC_2026_marche_etude_hydraulique_Dampierre.pdf", DocType.CCTP),
        ("4_DPGF_PNRHVC_2026_marche_etude_hydraulique_Dampierre.pdf", DocType.PRICE_FORM),
        ("RC_Exposition_MMI_Balades_211026.pdf", DocType.RC),
        ("Bordereau_modif_DCE_211026.pdf", DocType.AMENDMENT),
        ("Liste_QR_A2026035_181126.pdf", DocType.QA),
        ("CCP_commun_Scenographie_MMI_2026.pdf", DocType.CCP),
        ("DC1-2019.doc", DocType.CANDIDATURE_FORM),
        ("DC4_2023_Duree_contrat_sous_traitance.docx", DocType.CANDIDATURE_FORM),
        ("Cadre_de_candidature.docx", DocType.CANDIDATURE_FORM),
        ("Modele_Attestation_travailleurs_etrangers.docx", DocType.DECLARATION),
        ("Modele_Declaration_sur_honneur.docx", DocType.DECLARATION),
        ("Modele_Pouvoir_au_mandataire.docx", DocType.DECLARATION),
        ("Plan_MMI.pdf", DocType.ANNEX),
        ("Pre-programme_museographique.pdf", DocType.ANNEX),
        ("Descriptif_applications_numeriques.pdf", DocType.ANNEX),
    ],
)
def test_real_dossier_filenames_are_classified(filename, expected):
    assert classify(filename).doc_type == expected


def test_modification_bordereau_is_an_amendment_not_a_price_form():
    assert classify("Bordereau_modif_DCE_211026.pdf").doc_type == DocType.AMENDMENT


def test_content_is_used_when_the_name_says_nothing():
    result = classify("document_final.pdf", "RÈGLEMENT DE LA CONSULTATION\nMarché ...")
    assert result.doc_type == DocType.RC
    assert 0 < result.confidence < 1


def test_unknown_when_no_clue():
    assert classify("scan0001.pdf").doc_type == DocType.UNKNOWN


def test_qa_and_amendments_override_the_original_rules():
    assert precedence(DocType.QA) > precedence(DocType.RC) > precedence(DocType.CCTP) - 1
    assert precedence(DocType.AMENDMENT) > precedence(DocType.RC)


def test_candidate_forms_are_flagged():
    assert is_candidate_form(DocType.AE) and is_candidate_form(DocType.PRICE_FORM)
    assert not is_candidate_form(DocType.CCTP)


def test_date_in_filename():
    assert date_from_filename("Liste_QR_A2026035_181126.pdf") == date(2026, 11, 18)
    assert date_from_filename("RC_Exposition_MMI_Balades_211026.pdf") == date(2026, 10, 21)
    assert date_from_filename("CCP_commun_Scenographie_MMI_2026.pdf") is None
