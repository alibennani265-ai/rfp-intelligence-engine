from rfp_engine.domain.n7 import (
    business_units_for,
    consultants_needed,
    match_filieres,
    price_ht,
)


def test_filieres_are_matched_on_vocabulary():
    text = "Étude hydraulique : simulation du ruissellement et des crues sur un bassin de 405 ha."
    matches = match_filieres(text)
    assert matches[0].code == "MF2E" and "ruissellement" in matches[0].keywords
    assert match_filieres("Développement d'une application web et d'une API")[0].code == "SN"
    assert match_filieres("Rien à voir.") == []


def test_business_units():
    assert business_units_for(["MF2E"]) == ["Ingénierie", "Éco-Ingénierie"]
    assert business_units_for(["SN"]) == ["Digital & Data"]


def test_pricing_and_capacity():
    assert price_ht(16) == 8000
    assert consultants_needed(16, 8) == 2
    assert consultants_needed(17, 8) == 3
    assert consultants_needed(5, None) is None
