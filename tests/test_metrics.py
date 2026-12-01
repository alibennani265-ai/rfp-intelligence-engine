import math

from rfp_engine.evaluation.metrics import (
    contains_evidence,
    evidence_recall_at_k,
    hit_at_k,
    ndcg_at_k,
    normalize,
    reciprocal_rank,
    relevance_flags,
)


def docs(*texts: str) -> list[dict[str, str]]:
    return [{"text": t} for t in texts]


def test_normalize_unifies_apostrophes_case_and_whitespace():
    assert normalize("L’ACHETEUR\n  n’est   pas") == "l'acheteur n'est pas"


def test_contains_evidence_is_robust_to_pdf_line_breaks():
    assert contains_evidence("Le montant des pénalités\nn’est pas plafonné.", ["pénalités n'est pas plafonné"])


def test_flags_hit_and_mrr():
    flags = relevance_flags(docs("a", "pénalité 100 € par jour", "b"), ["100 € par jour"])
    assert flags == [False, True, False]
    assert hit_at_k(flags, 1) == 0.0
    assert hit_at_k(flags, 2) == 1.0
    assert reciprocal_rank(flags, 5) == 0.5
    assert reciprocal_rank([False, False], 5) == 0.0


def test_hit_is_not_satisfied_by_unrelated_documents():
    # ancien comportement : un mot-clé quelconque dans le texte concaténé suffisait
    assert not any(relevance_flags(docs("JEH moyen", "autre sujet"), ["442 € ht"]))


def test_evidence_recall_counts_each_expected_evidence():
    retrieved = docs("durée de 12 mois", "pénalité de 100 €")
    assert evidence_recall_at_k(retrieved, ["12 mois", "100 €", "absent"], k=2) == 2 / 3
    assert evidence_recall_at_k(retrieved, ["12 mois", "100 €"], k=1) == 0.5


def test_ndcg_perfect_and_degraded():
    assert ndcg_at_k([True, False, False], 3, n_relevant=1) == 1.0
    assert math.isclose(ndcg_at_k([False, True, False], 3, n_relevant=1), 1 / math.log2(3))
    assert ndcg_at_k([False, False], 2, n_relevant=1) == 0.0
    assert ndcg_at_k([True], 5, n_relevant=0) == 0.0


def test_contains_evidence_tolerates_pdf_hyphen_spacing():
    chunk = "5.7 : sous -traitance le titulaire peut sous -traiter une partie de l'exécution"
    assert contains_evidence(chunk, ["peut sous-traiter une partie de l'exécution"])
