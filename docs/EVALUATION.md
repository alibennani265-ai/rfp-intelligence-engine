# Protocole d'évaluation du retrieval

## Principe
Un passage est **pertinent** s'il contient au moins une *preuve* attendue pour la question (comparaison normalisée : casse, apostrophes, espaces). Les métriques ne dépendent ni des identifiants de chunks ni du découpage, donc des stratégies de chunking différentes restent comparables.

Ce que l'ancien harnais ne garantissait pas : un « hit » exigeait seulement qu'un mot-clé quelconque apparaisse dans le texte concaténé des 5 résultats, sur 10 questions et 31 blocs. Il est remplacé.

## Jeu de test — `data/eval/retrieval_eval.json`
40 questions, 3 corpus indexés séparément (comme l'API : un appel d'offres à la fois) :

| Corpus | Questions | Contenu |
|---|---:|---|
| `satt_axlr_26MAPA005` | 18 | CCTP + CCAP d'un marché de prestation IA full-stack (pénalités, régie déguisée, feuilles de temps, durée…) |
| `cojop_26056VNI_rc` | 10 | Règlement de consultation (lots, montants, critères, délais) |
| `kb_cnje_n7` | 12 | Base de connaissances CNJE / N7 (règles, filières, playbook) |

Chaque preuve est vérifiée contre le texte source à la construction ; l'évaluateur exclut et signale toute question dont la preuve est absente des blocs (erreur de jeu de test ou de parsing).

## Métriques
Hit@1/3/5, Recall@5 sur les preuves, MRR@10, nDCG@10 (binaire), latence moyenne.

## Ablation
`dense` (bge-m3) · `bm25` · `hybrid` (fusion RRF) · `hybrid_rerank` (RRF + cross-encoder). Chaque amélioration du retrieval se justifie par l'écart mesuré entre modes ou entre deux rapports.

## Utilisation
```bash
make eval TAG=baseline      # écrit reports/eval_baseline.{json,md}
uv run pytest tests/test_metrics.py
```
Les corpus dont les PDF sont absents (clone sans `data/*.pdf`) sont ignorés avec un avertissement.

## Limites connues
- Les preuves ciblent des clauses précises : le jeu mesure le retrieval, pas la qualité rédactionnelle des réponses (évaluation de la génération : étape suivante).
- 40 questions : les écarts de moins de ~5 points ne sont pas significatifs.
