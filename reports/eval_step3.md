# Évaluation du retrieval — `step3`

Modèles : `BAAI/bge-m3` + `cross-encoder/ms-marco-MiniLM-L-6-v2` · top-10 · corpus : {'satt_axlr_26MAPA005': 96, 'cojop_26056VNI_rc': 51, 'kb_cnje_n7': 71}

| Mode | Hit@1 | Hit@3 | Hit@5 | Recall@5 (preuves) | MRR@10 | nDCG@10 | Latence moy. | N |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dense | 0.74 | 0.90 | 0.97 | 0.97 | 0.83 | 0.85 | 26 ms | 39 |
| bm25 | 0.72 | 0.97 | 0.97 | 0.97 | 0.83 | 0.86 | 0 ms | 39 |
| hybrid | 0.77 | 0.97 | 1.00 | 1.00 | 0.87 | 0.90 | 25 ms | 39 |
| hybrid_rerank | 0.72 | 0.90 | 1.00 | 1.00 | 0.82 | 0.85 | 197 ms | 39 |

Questions exclues (preuve absente des blocs, à corriger dans le jeu de test ou le parsing) : ['s16']

## Échecs hit@5 du mode `hybrid_rerank` (0)

