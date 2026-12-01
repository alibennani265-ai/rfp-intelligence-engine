from rfp_engine.ingestion.text_utils import is_toc_line, tokenize_fr


def test_toc_lines_are_detected():
    assert is_toc_line("14.4 EXECUTION DE LA PRESTATION AUX FRAIS ET RISQUES ........ 23")
    assert is_toc_line("1. Projet .................................................... 3")
    assert is_toc_line("........................................")


def test_normal_lines_are_kept():
    assert not is_toc_line("Le montant des pénalités n'est pas plafonné.")
    assert not is_toc_line("Voir article 5.2... ci-dessous")  # trois points seulement


def test_tokenizer_folds_accents_punctuation_and_plurals():
    assert tokenize_fr("Les pénalités ne sont pas plafonnées") == ["penalite", "plafonnee"]
    assert tokenize_fr("pénalité") == ["penalite"]
    assert "8241" in tokenize_fr("article L.8241-1 du Code du travail")


def test_tokenizer_keeps_numbers_and_acronyms():
    assert tokenize_fr("JEH 442 € HT") == ["jeh", "442", "ht"]
