# Évaluation du retrieval — `baseline`

Modèles : `BAAI/bge-m3` + `cross-encoder/ms-marco-MiniLM-L-6-v2` · top-10 · corpus : {'satt_axlr_26MAPA005': 105, 'cojop_26056VNI_rc': 60, 'kb_cnje_n7': 71}

| Mode | Hit@1 | Hit@3 | Hit@5 | Recall@5 (preuves) | MRR@10 | nDCG@10 | Latence moy. | N |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dense | 0.74 | 0.90 | 0.97 | 0.97 | 0.83 | 0.85 | 33 ms | 39 |
| bm25 | 0.64 | 0.82 | 0.85 | 0.85 | 0.74 | 0.78 | 0 ms | 39 |
| hybrid | 0.74 | 0.87 | 0.97 | 0.97 | 0.82 | 0.85 | 26 ms | 39 |
| hybrid_rerank | 0.72 | 0.92 | 0.95 | 0.95 | 0.82 | 0.86 | 252 ms | 39 |

Questions exclues (preuve absente des blocs, à corriger dans le jeu de test ou le parsing) : ['s16']

## Échecs hit@5 du mode `hybrid_rerank` (2)

- **s07** (factoid) — rang du 1er pertinent : 8
  - Pages 3-4 | Article 1 : Objet et forme du Marché – Procédure de passation | '................................ 23\n14.4 EXECUTION DE LA PRESTATION AUX FRAIS ET RISQUES .'
  - Pages 2-3 | 1. Projet | '......................................................................... 4\n\nSATT AxLR / 2'
  - Pages 8-9 | 5.2 : Conduite des prestations et garantie de compétences | 'vues à l’article 14.1 ci-dessous.\n(ii) Le Titulaire garantit l’exécution des prestations d'
- **r10** (factoid) — rang du 1er pertinent : 7
  - Page 10 | 7.3. Examen des candidatures | 's opérateurs économiques.\nLes candidats peuvent créer un formulaire DUME à l’adresse suiva'
  - Page 8 | 6.3. Interdiction de participation des soumissionnaires ayant des liens avec la | "r lesquelles le\ncandidat s'appuie (à l’exception du DC1).\nTout sous-traitant ne peut comme"
  - Page 6 | 5. INFORMATION DES CANDIDATS | 'ibilité de passer un marché négocié avec le titulaire de l’accord -cadre pour des\nprestati'
