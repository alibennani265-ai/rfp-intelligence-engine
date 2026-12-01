# Évaluation du retrieval — `step4-bge`

Modèles : `BAAI/bge-m3` + `BAAI/bge-reranker-v2-m3` · top-10 · corpus : {'satt_axlr_26MAPA005': 96, 'cojop_26056VNI_rc': 51, 'kb_cnje_n7': 71}

| Mode | Hit@1 | Hit@3 | Hit@5 | Recall@5 (preuves) | MRR@10 | nDCG@10 | Latence moy. | N |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dense | 0.75 | 0.90 | 0.97 | 0.97 | 0.84 | 0.86 | 140 ms | 40 |
| bm25 | 0.72 | 0.97 | 0.97 | 0.97 | 0.83 | 0.86 | 0 ms | 40 |
| hybrid | 0.78 | 0.97 | 1.00 | 1.00 | 0.88 | 0.90 | 27 ms | 40 |
| hybrid_rerank | 0.88 | 1.00 | 1.00 | 1.00 | 0.93 | 0.95 | 4355 ms | 40 |

## Échecs hit@5 du mode `hybrid_rerank` (0)

