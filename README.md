<div align="center">

# RFP Intelligence Engine

**Analyse de dossiers d'appels d'offres pour N7 Consulting, Junior-Entreprise de l'ENSEEIHT.**
RAG hybride local : on dépose le dossier complet, on pose ses questions, chaque réponse cite la pièce et la page.

[![CI](https://github.com/alibennani265-ai/rfp-intelligence-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/alibennani265-ai/rfp-intelligence-engine/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Ruff](https://img.shields.io/badge/lint-ruff-000000?style=flat)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

## Le problème

Un dossier de consultation (DCE) n'est pas un PDF : c'est un règlement (RC), des cahiers des
clauses (CCTP, CCAP), un acte d'engagement, un bordereau de prix, des formulaires DC1/DC4, des
annexes, et souvent une liste de questions/réponses ou une modification publiée en cours de
consultation, qui **change les règles du règlement initial**. Rater une de ces corrections
(pondération des critères, date limite, pièce exigée) suffit à perdre l'appel d'offres.

## Ce que fait le moteur

- **Ingestion d'un dossier entier** : pièces isolées ou archives `.zip` (imbriquées comprises),
  PDF, DOCX, XLSX, DOC Word 97, TXT/MD ; OCR Tesseract des pages scannées ; doublons détectés.
- **Classement des pièces** (RC, CCTP, CCAP, AE, DPGF/BPU, Q&R, modification du DCE,
  formulaires, annexes) et **priorité des sources** : une Q&R ou un avenant l'emporte sur le RC.
- **Recherche hybride** : `bge-m3` (dense) + BM25 français, fusion RRF, reranking
  `bge-reranker-v2-m3`, filtrable par type de pièce.
- **Réponses citées et contrôlées** : chaque affirmation renvoie à `[n]` = pièce + page ; les
  citations hors liste et les **chiffres absents des extraits cités** sont signalés ; si le
  dossier ne contient pas l'information, le moteur le dit au lieu d'inventer.
- **Manifeste** : ce qui a été lu, ce qui manque (page scannée, format non pris en charge) et pourquoi.
- **100 % local possible** (Ollama), API FastAPI, image Docker, CI.

## Résultats mesurés (retrieval)

40 questions annotées sur 3 corpus (CCTP + CCAP d'un marché de développement, RC d'un marché
public, base de connaissances CNJE / N7), preuve textuelle vérifiée pour chaque question.
Détails et protocole : [`docs/EVALUATION.md`](docs/EVALUATION.md).

| Mode | Hit@1 | Hit@3 | MRR@10 | nDCG@10 | Latence (MacBook Air) |
|---|---:|---:|---:|---:|---:|
| Dense (`bge-m3`) | 0.75 | 0.90 | 0.84 | 0.86 | 140 ms |
| BM25 français | 0.72 | 0.97 | 0.83 | 0.86 | < 1 ms |
| Hybride (RRF) | 0.78 | 0.97 | 0.88 | 0.90 | 27 ms |
| **Hybride + `bge-reranker-v2-m3`** | **0.88** | **1.00** | **0.93** | **0.95** | 4.4 s |

Le reranker anglais `ms-marco-MiniLM` utilisé auparavant faisait **moins bien que l'hybride
seul** (Hit@1 0.72) : rapport d'ablation dans [`reports/`](reports/).

## Architecture

```mermaid
flowchart LR
    subgraph Ingestion
        Z["Dossier .zip / pièces"] --> X["Extraction sûre<br/>(zip slip, bombes, doublons)"]
        X --> L["Lecteurs PDF · DOCX · XLSX · DOC<br/>OCR des pages scannées"]
        L --> C["Classement des pièces<br/>type · date · priorité"]
        C --> K["Découpage par article<br/>+ en-tête contextuel"]
    end
    subgraph Index["Index par dossier"]
        K --> D[("Qdrant<br/>bge-m3")]
        K --> B[("BM25<br/>français")]
    end
    subgraph Question
        Q["Question"] --> R["RRF + reranker"]
        D --> R
        B --> R
        R --> O["+ meilleurs extraits Q&R / avenants"]
        O --> G["LLM (Ollama / LiteLLM)"]
        G --> V["Contrôles : citations,<br/>chiffres, abstention"]
    end
    V --> API["API FastAPI"]
```

Choix d'ingénierie détaillés : [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Démarrage

### En local

```bash
git clone https://github.com/alibennani265-ai/rfp-intelligence-engine.git
cd rfp-intelligence-engine
uv sync                                  # dépendances figées par uv.lock
ollama pull llama3.1:8b                  # LLM local (https://ollama.com)
uv run uvicorn rfp_engine.api.main:app --port 8000
```

Optionnel : `brew install tesseract tesseract-lang poppler` (OCR des pages scannées).

### Avec Docker

```bash
docker compose up --build -d
docker compose exec ollama ollama pull llama3.1:8b
```

### Utilisation

```bash
# Déposer un dossier (archive du DCE ou pièces une par une)
curl -F "name=Etude hydraulique Dampierre" -F "files=@DCE.zip" localhost:8000/dossiers

# Voir les pièces reconnues
curl localhost:8000/dossiers/etude-hydraulique-dampierre

# Poser une question
curl -H "Content-Type: application/json" \
     -d '{"question": "Quels sont les critères de jugement et leur pondération ?"}' \
     localhost:8000/dossiers/etude-hydraulique-dampierre/ask
```

Documentation interactive de l'API : http://localhost:8000/docs

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | État, modèles configurés, OCR disponible |
| `POST` | `/dossiers` | Dépôt de pièces et/ou d'archives zip → manifeste |
| `GET` | `/dossiers` · `/dossiers/{id}` | Liste des dossiers · manifeste d'un dossier |
| `DELETE` | `/dossiers/{id}` | Suppression (fichiers + index) |
| `POST` | `/dossiers/{id}/search` | Recherche, filtrable par type de pièce (`["rc", "qa"]`) |
| `POST` | `/dossiers/{id}/ask` | Réponse citée + contrôles (`grounded`, `unverified_figures`) |

## Développement

```bash
uv run pytest -q                 # tests rapides : modèles factices, aucun téléchargement
uv run ruff check src tests
make eval TAG=mon-essai          # évaluation du retrieval (modèles réels)
```

```text
src/rfp_engine/
├── ingestion/   loaders (formats, OCR) · doc_types (classement) · chunking · dossier (zip, manifeste)
├── retrieval/   vector_store (Qdrant + BM25 + RRF + reranker) · models (chargement unique)
├── synthesis/   answering (citations, contrôles) · llm (LiteLLM) · generator (fiche go/no-go)
├── evaluation/  metrics · evaluator (ablation dense / BM25 / hybride / reranker)
├── service.py   dossiers : ingestion, recherche, questions
└── api/         main (routes /dossiers) · legacy (anciennes routes de l'interface Streamlit)
```

## Limites connues et suite

- L'interface Streamlit utilise encore les anciennes routes « un PDF à la fois » ; elle sera
  refaite autour des dossiers.
- L'évaluation porte sur le retrieval ; l'évaluation des réponses (fidélité aux sources) et un
  jeu de questions sur des dossiers complets sont en cours.
- Un LLM 8B local reste limité pour les raisonnements longs ; tout modèle LiteLLM peut être
  configuré (`LLM_MODEL`), au prix de la confidentialité si le modèle est distant.

## Licence

[MIT](LICENSE). Projet développé pour N7 Consulting (Junior-Entreprise de l'ENSEEIHT).
