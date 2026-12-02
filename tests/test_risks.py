import pytest

from rfp_engine.analysis.risks import detect_risks, fold_same_length


def chunk(text, doc_type="ccap", precedence=3, page=4, cid="d/ccap#001"):
    return {"id": cid, "text": text,
            "metadata": {"doc_type": doc_type, "precedence": precedence, "source_file": f"{doc_type}.pdf",
                         "page_start": page, "page_end": page}}


def codes(texts):
    return [r.code for r in detect_risks([chunk(t, cid=f"c#{i}") for i, t in enumerate(texts)])]


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Les prestations sont exécutées en régie dans les locaux du pouvoir adjudicateur.", "regie"),
        ("Le titulaire assure une astreinte téléphonique 24h/24.", "astreinte"),
        ("Une maintenance corrective est due pendant trois ans.", "maintenance_longue"),
        ("Les pénalités de retard ne sont pas plafonnées.", "penalites_non_plafonnees"),
        ("Le titulaire est tenu à une obligation de résultat.", "obligation_resultat"),
        ("Le titulaire consent une cession exclusive des droits patrimoniaux.", "cession_pi"),
        ("Les prestations font l'objet d'une garantie minimale d'un an.", "garantie_longue"),
        ("Un chiffre d'affaires annuel minimum de 500 000 € est exigé.", "chiffre_affaires_minimum"),
        ("Le candidat fournit au moins trois références de moins de cinq ans.", "references_exigees"),
        ("Les intervenants disposent d'une habilitation secret défense.", "habilitation"),
        ("Un consultant est présent sur site à temps plein.", "presence_continue"),
        ("La signature électronique de l'acte d'engagement est requise.", "signature_electronique"),
        ("La visite des lieux est obligatoire avant la remise des offres.", "visite_obligatoire"),
    ],
)
def test_each_rule_fires_on_a_typical_clause(text, code):
    assert code in codes([text])


@pytest.mark.parametrize(
    "text",
    [
        "Les prestations ne sont pas exécutées en régie : elles sont rémunérées au forfait.",
        "Le comptable public gère la régie d'avances de la collectivité.",
        "Une astreinte journalière de 50 € est appliquée en cas de retard de production.",
        "La garantie de conformité est de trois mois après la réception.",
        "L'avance correspond à l'option B mentionnée à l'article 11 du CCAG-PI.",
        "Les pénalités de retard sont plafonnées à 10 % du montant du marché.",
    ],
)
def test_negations_exclusions_and_harmless_clauses_do_not_fire(text):
    assert codes([text]) == []


def test_text_split_over_lines_still_matches():
    assert "regie" in codes(["prestation exécutée en\nrégie"])


def test_findings_are_sorted_by_severity_and_cite_their_source():
    risks = detect_risks([
        chunk("La visite est obligatoire.", cid="a#1"),
        chunk("Les prestations sont réalisées en régie.", doc_type="rc", precedence=4, page=7, cid="b#2"),
    ])
    assert [r.severity for r in risks] == ["bloquant", "mineur"]
    evidence = risks[0].evidence[0]
    assert evidence.chunk_id == "b#2" and evidence.location == "rc.pdf, p. 7"
    assert "régie" in evidence.excerpt  # l'extrait garde ses accents


def test_evidence_is_capped_and_prefers_high_precedence_pieces():
    chunks = [chunk("Exécution en régie.", doc_type="annex", precedence=1, cid=f"annex#{i}") for i in range(5)]
    chunks.append(chunk("Exécution en régie.", doc_type="qa", precedence=5, cid="qa#1"))
    risk = detect_risks(chunks)[0]
    assert len(risk.evidence) == 3 and risk.evidence[0].chunk_id == "qa#1"


def test_folding_keeps_positions():
    text = "Pénalités ÉLEVÉES"
    assert len(fold_same_length(text)) == len(text) and fold_same_length(text) == "penalites elevees"
