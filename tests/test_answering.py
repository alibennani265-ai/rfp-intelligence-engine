from rfp_engine.synthesis.answering import (
    ABSTAIN_MARKER,
    answer_question,
    build_messages,
    normalize_citations,
    parse_citations,
    to_sources,
    unverified_figures,
)

HITS = [
    {"id": "mmi/rc#012", "section": "Article 5", "score": 0.91,
     "text": "Lot 2 : valeur technique 80 %, prix 20 %.",
     "metadata": {"source_file": "RC_211026.pdf", "doc_type": "rc", "type_label": "Règlement de la consultation (RC)",
                  "page_start": 12, "page_end": 12, "doc_date": "2026-10-21", "precedence": 4}},
    {"id": "mmi/qr#004", "section": "Question 3", "score": 0.88,
     "text": "Réponse : pour le lot 2, la valeur technique compte pour 60 % et le prix pour 40 %. Avance de 50 000 € HT.",
     "metadata": {"source_file": "Liste_QR_181126.pdf", "doc_type": "qa", "type_label": "Questions / réponses",
                  "page_start": 3, "page_end": 4, "doc_date": "2026-11-18", "precedence": 5}},
]


def fake_llm(reply):
    calls = []

    def llm(messages):
        calls.append(messages)
        return reply

    llm.calls = calls
    return llm


def test_prompt_numbers_sources_with_piece_page_date_and_priority():
    messages = build_messages("Pondération du lot 2 ?", to_sources(HITS))
    user = messages[1]["content"]
    assert "[1] (Règlement de la consultation (RC) — RC_211026.pdf, p. 12 — Article 5 — daté du 2026-10-21 — priorité 4)" in user
    assert "[2] (Questions / réponses — Liste_QR_181126.pdf, p. 3-4" in user
    assert user.endswith("Question : Pondération du lot 2 ?")
    assert "priorité" in messages[0]["content"]


def test_grounded_answer():
    llm = fake_llm("Pour le lot 2 : valeur technique 60 % et prix 40 % [2], le RC initial disait 80/20 [1].")
    answer = answer_question("Pondération du lot 2 ?", HITS, llm)
    assert answer.cited == [1, 2] and answer.grounded and not answer.abstained
    assert answer.to_dict()["sources"][1]["location"] == "Liste_QR_181126.pdf, p. 3-4"


def test_invented_figure_and_bad_citation_are_flagged():
    answer = answer_question("Pondération ?", HITS, fake_llm("Valeur technique 70 % [2][7]."))
    assert answer.invalid_citations == [7]
    assert answer.unverified_figures == ["70"]
    assert not answer.grounded


def test_figures_match_despite_thousand_separators():
    sources = to_sources(HITS)
    assert unverified_figures("Une avance de 50000 € HT est prévue [2].", sources) == []


def test_abstention_from_the_model():
    answer = answer_question("Visite obligatoire ?", HITS, fake_llm(f"{ABSTAIN_MARKER}. Demander à l'acheteur."))
    assert answer.abstained and not answer.grounded and answer.unverified_figures == []


def test_no_hit_abstains_without_calling_the_model():
    llm = fake_llm("ne doit pas être appelé")
    answer = answer_question("Question ?", [], llm)
    assert answer.abstained and llm.calls == []


def test_citation_lists():
    assert parse_citations("Oui [1, 3] et [2;4] mais [9]", 4) == ([1, 2, 3, 4], [9])


def test_year_and_hour_are_two_figures_but_thousands_are_one():
    sources = to_sources([{**HITS[0], "text": "Remise le mardi 15 décembre 2026 à 14 h ; avance de 50 000 €."}])
    assert unverified_figures("Remise le 15 décembre 2026 14 heures [1].", sources) == []
    assert unverified_figures("Avance de 50 000 € [1].", sources) == []
    assert unverified_figures("Avance de 60 000 € [1].", sources) == ["60 000"]


def test_alternative_citation_brackets_are_understood():
    assert normalize_citations("Soixante jours【1】 et【2†source】.") == "Soixante jours[1] et[2]."
    answer = answer_question("Validité ?", HITS, fake_llm("Le prix compte pour 40 %【2】."))
    assert answer.cited == [2] and answer.grounded
