from rfp_engine.synthesis.answering import to_sources
from rfp_engine.synthesis.assistant import (
    MAX_SOURCE_CHARS,
    build_chat_messages,
    chat,
    retrieval_query,
)

HITS = [
    {"id": "d/rc#1", "text": "Date limite : 15 décembre 2026 à 14 h.", "section": "Article 3",
     "metadata": {"source_file": "RC.pdf", "type_label": "Règlement de la consultation (RC)",
                  "page_start": 2, "page_end": 2, "precedence": 4}},
    {"id": "n7#1", "text": "La filière MF2E couvre l'hydraulique et la simulation des écoulements.",
     "metadata": {"source_file": "CATALOGUE.md", "type_label": "Base de connaissances N7"}},
]
HISTORY = [
    {"role": "user", "content": "Quelle est la date limite ?"},
    {"role": "assistant", "content": "Le 15 décembre 2026 à 14 h [1]."},
]


def test_messages_carry_sources_history_and_question():
    messages = build_chat_messages("Et l'heure exacte ?", HISTORY, to_sources(HITS))
    assert messages[0]["role"] == "system" and "[2] (Base de connaissances N7 — CATALOGUE.md" in messages[0]["content"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[-1]["content"] == "Et l'heure exacte ?"


def test_short_follow_up_is_searched_with_the_previous_question():
    assert retrieval_query("et pour le lot 2 ?", HISTORY) == "Quelle est la date limite ? et pour le lot 2 ?"
    assert retrieval_query("Question complète sans relance", []) == "Question complète sans relance"


def test_cited_general_and_absent_answers():
    cited = chat("Date limite ?", [], HITS, lambda m: "Le 15 décembre 2026 à 14 h [1].")
    assert cited.grounded and not cited.general
    general = chat("Comment structurer un mémoire technique ?", [], HITS,
                   lambda m: "Une partie par critère, du plus au moins pondéré (connaissance générale).")
    assert general.general and general.unverified_figures == []
    absent = chat("Visite obligatoire ?", [], HITS, lambda m: "INFORMATION ABSENTE DU DOSSIER.")
    assert absent.abstained and not absent.general


def test_prompt_stays_within_free_api_quotas():
    long_text = "Le titulaire remet un rapport détaillé de la campagne de mesures. " * 60
    hits = [{"id": f"d#{i}", "text": long_text, "metadata": {"source_file": f"P{i}.pdf"}} for i in range(10)]
    history = [{"role": "assistant", "content": long_text}] * 6
    seen = []
    chat("Que contient le rapport ?", history, hits, lambda m: seen.append(m) or "Un rapport [10].")
    system, *turns = seen[0]
    assert all(f"[{n}] (" in system["content"] for n in range(1, 11))  # aucun extrait retiré
    assert len(system["content"]) < MAX_SOURCE_CHARS + 3_000
    assert sum(len(t["content"]) for t in turns) < 9_000
