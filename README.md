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

## Ce que fait l'outil

Une interface aux couleurs de N7 Consulting : on dépose n'importe quel appel d'offres (un PDF ou
le zip complet du DCE), on obtient une **décision go / no-go argumentée** et un **dossier
d'avant-vente**, puis on pose ses questions au dossier.

- **Ingestion d'un dossier entier** : pièces isolées ou archives `.zip` (imbriquées comprises),
  PDF, DOCX, XLSX, DOC Word 97, TXT/MD ; OCR Tesseract des pages scannées ; doublons détectés.
- **Classement des pièces** (RC, CCTP, CCAP, AE, DPGF/BPU, Q&R, modification du DCE,
  formulaires, annexes) et **priorité des sources** : une Q&R ou un avenant l'emporte sur le RC.
- **Fiche du marché citée** : acheteur, dates, critères et pondérations, tranches, prix, pièces
  à fournir ; chaque valeur renvoie à la pièce et à la page, chaque chiffre est vérifié.
- **Risques pour une Junior-Entreprise**, détectés par règles avec l'extrait exact : régie,
  astreinte, pénalités non plafonnées, cession de PI, garantie longue, CA minimum, habilitation…
- **Chiffrage et équipe** : découpage de la mission en lots, JEH à 500 € HT, nombre
  d'intervenants nécessaire pour tenir le délai, filières SN / 3EA / MF2E.
- **Décision explicable** sur trois axes (risques CNJE et juridiques, chances de gagner,
  rentabilité) : chaque point du score est justifié ; un risque bloquant impose un no-go.
- **Réponse à préparer** : recommandations priorisées et liste des pièces à rendre ; export du
  dossier d'avant-vente.
- **Questions citées** : recherche hybride `bge-m3` + BM25 + reranker `bge-reranker-v2-m3` ;
  citations contrôlées, chiffres vérifiés, abstention si le dossier ne contient pas l'information.
- **Assistant IA** : toute question, sur un dossier, sur N7 (base de connaissances : filières,
  règles CNJE, études passées) ou en général, avec la mémoire de la conversation.
- **Modèle au choix** : LLM local via Ollama (rien ne sort de la machine) ou modèle par API
  pour les DCE publics, par exemple GPT-OSS 120B gratuit sur Groq. API FastAPI, Docker, CI.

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
./scripts/start.sh                       # API + interface : http://localhost:8501
```

Tout se fait ensuite dans l'interface : déposer un PDF ou un zip, lire l'analyse, poser des
questions. Pour lancer les deux séparément : `make run-api` puis `uv run streamlit run app.py`.

Modèle plus fort et plus rapide, gratuit : créez une clé sur [console.groq.com](https://console.groq.com),
puis dans `.env` (copié depuis `.env.example`) :

```
API_LLM_MODEL=groq/openai/gpt-oss-120b,groq/openai/gpt-oss-20b
GROQ_API_KEY=...
```

Optionnel : `brew install tesseract tesseract-lang poppler` (OCR des pages scannées).

### Avec Docker

```bash
docker compose up --build -d
docker compose exec ollama ollama pull llama3.1:8b
# interface : http://localhost:8501 · API : http://localhost:8000/docs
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
| `POST` | `/dossiers/{id}/analysis` | Lance l'analyse d'avant-vente en arrière-plan |
| `GET` | `/dossiers/{id}/analysis` | Progression et rapport (fiche, risques, chiffrage, décision) |
| `GET` | `/models` | Modèles disponibles (local, API si la clé est configurée) |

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
├── analysis/    facts (fiche citée) · risks (règles CNJE) · scoring (chiffrage, go / no-go) · presales
├── synthesis/   answering (citations, contrôles) · llm (LiteLLM)
├── domain/      n7 (tarif, capacité, filières, Business Units)
├── evaluation/  metrics · evaluator (ablation dense / BM25 / hybride / reranker)
├── ui/          app (Streamlit) · theme (charte N7) · client (API) · report (export)
├── service.py   dossiers : ingestion, recherche, questions, analyse en arrière-plan
└── api/         main (routes FastAPI)
```

## Limites connues et suite

- Analyse complète du dossier Dampierre (5 pièces, 189 extraits) : environ 16 minutes avec
  `llama3.1:8b` en local sur un MacBook Air, 1 min 40 s avec GPT-OSS 120B sur Groq.
- L'évaluation porte sur le retrieval ; l'évaluation des fiches et des réponses (fidélité aux
  sources) sur des dossiers complets est la prochaine étape.
- Le chiffrage est calculé à partir des tâches que le modèle repère et de leur complexité : une
  estimation à valider avec le chef de projet avant de la reporter dans l'acte d'engagement.

## Licence

[MIT](LICENSE). Projet développé pour N7 Consulting (Junior-Entreprise de l'ENSEEIHT).
