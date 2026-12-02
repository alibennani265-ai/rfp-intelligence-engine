"""Évaluation reproductible du retrieval, avec ablation dense / BM25 / hybride / hybride + reranker.

Chaque corpus est indexé dans une base Qdrant en mémoire : l'évaluation ne touche jamais aux
données réelles. Usage :

    uv run python -m rfp_engine.evaluation.evaluator --tag baseline
"""

import argparse
import json
import os
import statistics
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from rfp_engine.evaluation.metrics import (
    contains_evidence,
    evidence_recall_at_k,
    hit_at_k,
    ndcg_at_k,
    reciprocal_rank,
    relevance_flags,
)
from rfp_engine.ingestion.parser import RFPParser
from rfp_engine.ingestion.study_ingestor import N7PastStudyIngestor
from rfp_engine.retrieval.models import load_encoder, load_reranker
from rfp_engine.retrieval.vector_store import HybridSearchEngine, SearchMode

MODES: tuple[SearchMode, ...] = ("dense", "bm25", "hybrid", "hybrid_rerank")
RETRIEVE_K = 10
EMBEDDING_MODEL = "BAAI/bge-m3"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"


def collect_corpus(spec: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Blocs d'un corpus, ou None si un fichier source est absent (PDF non versionné)."""
    if spec["type"] == "pdf":
        docs: list[dict[str, Any]] = []
        for file in spec["files"]:
            path = Path(file)
            if not path.exists():
                logger.warning(f"Fichier absent, corpus ignoré : {path}")
                return None
            for req in RFPParser(str(path)).parse():
                docs.append(
                    {
                        "id": f"{path.stem}:{req.requirement_id}",
                        "section": req.section,
                        "text": req.text,
                        "metadata": req.metadata,
                    }
                )
        return docs
    return N7PastStudyIngestor.collect_documents(spec["folder"])


def evaluate_question(
    engine: HybridSearchEngine,
    question: dict[str, Any],
    mode: SearchMode,
    n_relevant: int,
) -> dict[str, Any]:
    start = time.perf_counter()
    retrieved = engine.search(question["query"], top_k=RETRIEVE_K, mode=mode)
    latency_ms = (time.perf_counter() - start) * 1000
    flags = relevance_flags(retrieved, question["evidence"])
    first_rank = next((i for i, rel in enumerate(flags, start=1) if rel), None)
    return {
        "id": question["id"],
        "corpus": question["corpus"],
        "type": question["type"],
        "mode": mode,
        "first_relevant_rank": first_rank,
        "hit@1": hit_at_k(flags, 1),
        "hit@3": hit_at_k(flags, 3),
        "hit@5": hit_at_k(flags, 5),
        "evidence_recall@5": evidence_recall_at_k(retrieved, question["evidence"], 5),
        "mrr@10": reciprocal_rank(flags, RETRIEVE_K),
        "ndcg@10": ndcg_at_k(flags, RETRIEVE_K, n_relevant),
        "latency_ms": round(latency_ms, 1),
        "top3": [
            f"{d.get('section', '')} | {str(d.get('text', ''))[:90]!r}"
            for d in retrieved[:3]
        ],
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, float]:
    keys = ("hit@1", "hit@3", "hit@5", "evidence_recall@5", "mrr@10", "ndcg@10")
    out = {k: round(statistics.fmean(r[k] for r in rows), 4) for k in keys}
    out["latency_ms_mean"] = round(statistics.fmean(r["latency_ms"] for r in rows), 1)
    out["n"] = len(rows)
    return out


def run(
    dataset_path: str,
    modes: tuple[SearchMode, ...],
    reranker_model: str = RERANKER_MODEL,
) -> dict[str, Any]:
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    logger.info("Chargement des modèles (une seule fois pour tous les corpus)...")
    encoder = load_encoder(EMBEDDING_MODEL)
    reranker = load_reranker(reranker_model)

    rows: list[dict[str, Any]] = []
    skipped_corpora: list[str] = []
    unanswerable: list[str] = []
    corpus_sizes: dict[str, int] = {}

    for name, spec in dataset["corpora"].items():
        docs = collect_corpus(spec)
        if docs is None:
            skipped_corpora.append(name)
            continue
        corpus_sizes[name] = len(docs)
        engine = HybridSearchEngine(
            collection_name=name,
            db_path=":memory:",
            encoder=encoder,
            reranker=reranker,
        )
        engine.index_documents(docs)
        logger.info(f"Corpus '{name}' : {len(docs)} blocs indexés.")

        for question in (q for q in dataset["questions"] if q["corpus"] == name):
            n_relevant = sum(contains_evidence(d["text"], question["evidence"]) for d in docs)
            if n_relevant == 0:
                # la preuve n'apparaît dans aucun bloc : erreur de jeu de test ou de parsing
                unanswerable.append(question["id"])
                continue
            for mode in modes:
                rows.append(evaluate_question(engine, question, mode, n_relevant))

    by_mode = {m: aggregate([r for r in rows if r["mode"] == m]) for m in modes if any(r["mode"] == m for r in rows)}
    by_corpus = {
        c: {m: aggregate([r for r in rows if r["mode"] == m and r["corpus"] == c]) for m in by_mode}
        for c in corpus_sizes
    }
    return {
        "config": {
            "embedding_model": EMBEDDING_MODEL,
            "reranker_model": reranker_model,
            "retrieve_k": RETRIEVE_K,
            "dataset": dataset_path,
            "corpus_sizes": corpus_sizes,
        },
        "skipped_corpora": skipped_corpora,
        "unanswerable_question_ids": unanswerable,
        "by_mode": by_mode,
        "by_corpus": by_corpus,
        "rows": rows,
    }


def to_markdown(report: dict[str, Any], tag: str) -> str:
    lines = [f"# Évaluation du retrieval — `{tag}`", ""]
    cfg = report["config"]
    lines += [
        (
            f"Modèles : `{cfg['embedding_model']}` + `{cfg['reranker_model']}` · "
            f"top-{cfg['retrieve_k']} · corpus : {cfg['corpus_sizes']}"
        ),
        "",
        "| Mode | Hit@1 | Hit@3 | Hit@5 | Recall@5 (preuves) | MRR@10 | nDCG@10 | Latence moy. | N |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, m in report["by_mode"].items():
        lines.append(
            f"| {mode} | {m['hit@1']:.2f} | {m['hit@3']:.2f} | {m['hit@5']:.2f} | "
            f"{m['evidence_recall@5']:.2f} | {m['mrr@10']:.2f} | {m['ndcg@10']:.2f} | "
            f"{m['latency_ms_mean']:.0f} ms | {m['n']} |"
        )
    if report["skipped_corpora"]:
        lines += ["", f"Corpus ignorés (fichiers absents) : {report['skipped_corpora']}"]
    if report["unanswerable_question_ids"]:
        lines += [
            "",
            (
                "Questions exclues (preuve absente des blocs, à corriger dans le jeu de test "
                f"ou le parsing) : {report['unanswerable_question_ids']}"
            ),
        ]
    best = "hybrid_rerank" if "hybrid_rerank" in report["by_mode"] else next(iter(report["by_mode"]))
    misses = [r for r in report["rows"] if r["mode"] == best and r["hit@5"] == 0.0]
    lines += ["", f"## Échecs hit@5 du mode `{best}` ({len(misses)})", ""]
    for r in misses:
        lines.append(f"- **{r['id']}** ({r['type']}) — rang du 1er pertinent : {r['first_relevant_rank']}")
        lines += [f"  - {t}" for t in r["top3"]]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="data/eval/retrieval_eval.json")
    parser.add_argument("--tag", default=datetime.now().strftime("%Y%m%d-%H%M"))
    parser.add_argument("--modes", nargs="+", default=list(MODES), choices=MODES)
    parser.add_argument("--out", default="reports")
    parser.add_argument(
        "--reranker",
        default=os.environ.get("RERANKER_MODEL", RERANKER_MODEL),
        help="Cross-encoder à évaluer (ex. BAAI/bge-reranker-v2-m3, multilingue).",
    )
    args = parser.parse_args()

    report = run(args.dataset, tuple(args.modes), args.reranker)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"eval_{args.tag}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    markdown = to_markdown(report, args.tag)
    (out_dir / f"eval_{args.tag}.md").write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
