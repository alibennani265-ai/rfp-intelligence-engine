"""Explique pourquoi la preuve d'une question n'est pas retrouvée dans les blocs d'un corpus.

    uv run python scripts/debug_evidence.py s16

Affiche, pour chaque preuve, les blocs qui en contiennent la plus longue portion commune,
ce qui montre si le problème vient de l'extraction du PDF, du découpage ou du jeu de test.
"""

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

from rfp_engine.evaluation.evaluator import collect_corpus
from rfp_engine.evaluation.metrics import normalize


def main(question_id: str, dataset_path: str = "data/eval/retrieval_eval.json") -> None:
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    question = next(q for q in dataset["questions"] if q["id"] == question_id)
    docs = collect_corpus(dataset["corpora"][question["corpus"]]) or []
    print(f"{question_id}: {question['query']}  ({len(docs)} blocs)\n")
    for evidence in question["evidence"]:
        target = normalize(evidence)
        print(f"Preuve attendue : {target!r}")
        scored = []
        for doc in docs:
            haystack = normalize(doc["text"])
            match = SequenceMatcher(None, target, haystack, autojunk=False).find_longest_match(
                0, len(target), 0, len(haystack)
            )
            scored.append((match.size, doc["id"], haystack, match.b, match.size))
        for size, doc_id, haystack, start, length in sorted(scored, reverse=True)[:3]:
            print(f"  [{size}/{len(target)} car.] {doc_id}")
            print(f"    …{haystack[max(0, start - 60) : start + length + 60]}…")
        print()


if __name__ == "__main__":
    main(sys.argv[1])
