<div align="center">

<img src="docs/images/banner.svg" alt="RFP Intelligence Engine : l'avant-vente d'un appel d'offres en deux minutes" width="100%">

[![CI](https://github.com/alibennani265-ai/rfp-intelligence-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/alibennani265-ai/rfp-intelligence-engine/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Ruff](https://img.shields.io/badge/lint-ruff-000000)](https://github.com/astral-sh/ruff)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-EEB443)](LICENSE)
[![Déployé chez N7 Consulting](https://img.shields.io/badge/d%C3%A9ploy%C3%A9%20chez-N7%20Consulting-EEB443?labelColor=1E2B4D)](https://www.n7consulting.fr)

</div>

**On dépose un appel d'offres, un PDF ou le zip du dossier complet. L'outil dit s'il faut y répondre, chiffre la mission en JEH, propose une méthodologie et répond à toutes les questions sur le dossier, en citant la pièce et la page.**

> **Statut :** déployé en interne chez [N7 Consulting](https://www.n7consulting.fr), la Junior-Entreprise de l'ENSEEIHT. Le pôle commercial s'en sert pour trier les appels d'offres et préparer ses réponses.

```mermaid
flowchart LR
    A["Dossier de consultation<br/>PDF · Word · Excel · zip"]:::doc --> B["Lecture et classement<br/>RC, CCTP, CCAP, Q&R…"]
    B --> C[("Index du dossier<br/>bge-m3 + BM25")]:::store
    C --> D["Recherche hybride<br/>RRF + reranker"]
    D --> E["Fiche du marché<br/>citée pièce et page"]
    B --> F["Risques CNJE<br/>14 règles"]
    E --> G["Chiffrage en JEH<br/>calculé par le code"]
    F --> H{{"GO / NO-GO<br/>3 axes"}}:::gold
    G --> H
    G --> I["Méthodologie<br/>retouchée en discutant"]
    H --> J["Assistant IA cité<br/>NVIDIA Nemotron"]:::gold
    I --> J
    D --> J
    classDef default fill:#12304D,stroke:#2A4B72,color:#FFFFFF
    classDef doc fill:#FFFFFF,stroke:#12304D,color:#12304D
    classDef store fill:#1B3D60,stroke:#F5B321,color:#FFFFFF
    classDef gold fill:#F5B321,stroke:#F5B321,color:#12304D
```

<p align="center">
  <img src="docs/images/dashboard.png" alt="Tableau de bord des appels d'offres aux couleurs de N7 Consulting" width="92%">
  <br><sub>Le tableau de bord du pôle commercial : chaque appel d'offres, sa décision, son score et sa date de remise</sub>
</p>

## Résultats clés

| | Résultat | Comment c'est obtenu |
|---|---|---|
| ⏱ **Analyse complète d'un dossier** | **1 min 30 à 2 min**, contre une demi-journée de lecture et de chiffrage à la main | Mesuré sur trois dossiers réels avec GPT-OSS 120B ; temps manuel : estimation |
| 📆 **Temps rendu au pôle commercial** | **Environ 35 h par mois** | Estimation : 10 appels d'offres par mois, 4 h de pré-analyse chacun, 30 min de relecture avec l'outil |
| 📈 **Appels d'offres étudiés** | **Deux à trois fois plus**, à effectif constant | Estimation tirée du temps gagné par dossier |
| 🎯 **Bon passage du dossier trouvé du premier coup** | **88 %**, et **100 %** dans les trois premiers | Mesuré sur 40 questions annotées ([protocole](docs/EVALUATION.md)) |
| 📑 **Fiche du marché remplie et sourcée** | **20 informations sur 28** sur un DCE de cinq pièces, chacune avec sa pièce et sa page | Mesuré sur un marché d'étude hydraulique |
| ⚖️ **Clauses à risque pour une Junior-Entreprise** | **14 règles CNJE et juridiques**, chacune reliée à l'extrait qui la déclenche | Vérifié par les tests automatisés |
| ✍️ **Méthodologie retouchée en une phrase** | **Moins d'une minute** par modification, rechiffrée et replanifiée aussitôt | Mesuré avec NVIDIA Nemotron 3 Ultra |
| 💶 **Coût d'une analyse** | **0 €** avec le modèle gratuit, **quelques centimes** avec Nemotron payant | Tarifs publics des fournisseurs |
| ✅ **Fiabilité du code** | **157 tests** automatisés, lancés avant chaque envoi | `uv run pytest` |

Les lignes marquées « estimation » reposent sur les hypothèses indiquées ; les autres sont mesurées.

## Pourquoi

Prenez un avis publié sur le BOAMP : une collectivité cherche un prestataire pour une étude technique, réponse sous dix jours. Le dossier de consultation compte cinq à quinze pièces : règlement de la consultation, CCTP, CCAP, acte d'engagement, bordereau de prix, formulaires, annexes. Souvent s'y ajoute, en cours de route, une liste de questions-réponses qui **change les règles du règlement initial** : pondération des critères, date limite, pièces exigées.

Pour une Junior-Entreprise, trois questions décident de tout, et il faut avoir lu tout le dossier pour y répondre :

1. **Peut-on répondre ?** Certaines clauses sont incompatibles avec le statut de Junior-Entreprise, ou trop risquées pour une association étudiante : travail en régie, pénalités non plafonnées, cession totale de la propriété intellectuelle, garantie longue, chiffre d'affaires minimum. Une seule suffit, et elle peut se cacher page 23 du CCAP.
2. **Peut-on gagner ?** Critères et pondération, temps restant pour répondre, adéquation avec les filières de l'école.
3. **Est-ce rentable ?** Combien de JEH, combien d'intervenants pour tenir le délai, quel prix face au budget de l'acheteur.

Vice-président et directeur commercial de N7 Consulting, c'est le travail que je faisais à la main, dossier après dossier. Trois constats m'ont poussé à le confier à un outil :

- **Le temps.** Lire et chiffrer un dossier complet prend des heures. On finit par ne répondre qu'aux appels d'offres qu'on a eu le temps de lire.
- **La mémoire.** Les mandats durent un an. Les règles de chiffrage, les pièges des CCAP et la façon de découper une mission partent avec chaque équipe.
- **La confiance.** Un LLM généraliste résume un CCTP, mais il invente des chiffres, ne cite pas ses pages et ne connaît ni les règles de la CNJE ni les filières de l'école. Et le cahier des charges confidentiel d'un client privé ne doit pas partir vers n'importe quelle API.

L'objectif : qu'un membre du pôle commercial, même arrivé le mois dernier, prenne une décision go / no-go argumentée en quelques minutes, avec la source de chaque information.

## Ce que fait l'outil

Le parcours tient en quatre étapes, affichées en haut de chaque dossier.

1. **Importer.** PDF (scans compris, par OCR), Word, Excel, ou l'archive zip du dossier. Chaque pièce est reconnue (RC, CCTP, CCAP, AE, bordereau de prix, Q&R, avenant), et une réponse de l'acheteur l'emporte sur le règlement initial.
2. **Analyser.** Fiche du marché (acheteur, dates, critères et pondération, budget, délai, pièces à rendre), avec la pièce et la page de chaque valeur. Risques CNJE et juridiques, chacun relié à l'extrait qui le déclenche et accompagné de sa parade. Chiffrage en JEH par tâche et équipe par filière (SN, 3EA, MF2E).
3. **Décider.** GO, GO sous conditions ou NO-GO, noté sur trois axes : risques, chances de gagner, rentabilité. Chaque point du score est justifié, et un risque bloquant impose un NO-GO.
4. **Préparer la réponse.** Une méthodologie phase par phase, que l'on retravaille en discutant avec l'IA. La liste des pièces à rendre et des recommandations classées par priorité. Un assistant qui répond à toute question sur l'appel d'offres.

<p align="center">
  <img src="docs/images/decision.png" alt="Recommandation go / no-go notée sur trois axes, avec la raison de chaque point" width="92%">
  <br><sub>Un dossier analysé : recommandation, charge, prix et raison de chaque point du score, sous le fil du parcours</sub>
</p>

<p align="center">
  <img src="docs/images/methodology.png" alt="Méthodologie proposée, retravaillée en discutant avec l'IA" width="92%">
  <br><sub>La méthodologie proposée se retravaille en une phrase avec l'IA, puis est rechiffrée et replanifiée</sub>
</p>

<p align="center">
  <img src="docs/images/assistant.png" alt="Assistant qui répond sur le dossier et cite ses sources" width="92%">
  <br><sub>L'assistant connaît le dossier et toute l'analyse, et cite ses sources</sub>
</p>

## Choix d'ingénierie


- **Le modèle lit et rédige, le code compte.** JEH, prix, équipe, semaines et score sont calculés à partir de ce que le modèle extrait. Il ne peut ni inventer ni retirer une charge. En contrepartie, le chiffrage ne vaut que par la liste des tâches repérées : c'est une estimation que le chef de projet valide.
- **Chaque information est sourcée.** Les citations `[n]` sont contrôlées après la génération, un chiffre absent des sources est signalé, et l'assistant dit quand le dossier ne contient pas la réponse.
- **La priorité des pièces est explicite.** Q&R et avenants passent avant le RC, qui passe avant les cahiers des clauses. Les meilleurs extraits de Q&R accompagnent chaque question, pour qu'une règle ne soit jamais citée sans sa correction.
- **Des règles plutôt qu'un modèle pour les risques.** Quatorze règles CNJE et juridiques, avec gestion des négations (« n'est pas soumis à pénalités »). Elles sont explicables et testables, mais une clause formulée de façon inattendue peut leur échapper.
- **Une recherche choisie sur mesure.** Le reranker multilingue `bge-reranker-v2-m3` a été retenu après comparaison : le reranker anglais testé avant dégradait les résultats en français.
- **Deux modèles, deux usages.** Un modèle rapide pour l'analyse (GPT-OSS 120B sur Groq), NVIDIA Nemotron 3 Ultra via OpenRouter pour la discussion, ou tout en local avec Ollama quand le dossier est confidentiel.

## Résultats détaillés

**Recherche dans le dossier.** 40 questions annotées sur trois corpus (CCTP et CCAP d'un marché de développement, RC d'un marché public, base de connaissances CNJE et N7), avec une preuve textuelle vérifiée pour chaque question. Protocole : [`docs/EVALUATION.md`](docs/EVALUATION.md).

| Mode | Hit@1 | Hit@3 | MRR@10 | nDCG@10 | Latence (MacBook Air) |
|---|---:|---:|---:|---:|---:|
| Dense (`bge-m3`) | 0.75 | 0.90 | 0.84 | 0.86 | 140 ms |
| BM25 français | 0.72 | 0.97 | 0.83 | 0.86 | < 1 ms |
| Hybride (RRF) | 0.78 | 0.97 | 0.88 | 0.90 | 27 ms |
| **Hybride + `bge-reranker-v2-m3`** | **0.88** | **1.00** | **0.93** | **0.95** | 4.4 s |

**Analyse complète.** Un dossier de cinq pièces est analysé en 1 min 40 s avec GPT-OSS 120B sur Groq, contre environ 16 minutes avec `llama3.1:8b` en local sur un MacBook Air.

## Lancer le projet

```bash
git clone https://github.com/alibennani265-ai/rfp-intelligence-engine.git
cd rfp-intelligence-engine
uv sync                          # dépendances figées par uv.lock
cp .env.example .env             # puis ajouter une clé d'API (voir ci-dessous)
./scripts/start.sh               # API et interface : http://localhost:8501
```

Tout se fait ensuite dans l'interface. Modèles conseillés dans `.env` :

```bash
API_LLM_MODEL=groq/openai/gpt-oss-120b,openrouter/nvidia/nemotron-3-ultra-550b-a55b
GROQ_API_KEY=...          # gratuit : console.groq.com
OPENROUTER_API_KEY=...    # openrouter.ai
```

Pour tout garder en local : installer [Ollama](https://ollama.com), puis `ollama pull llama3.1:8b`. Pour l'OCR des scans : `brew install tesseract tesseract-lang poppler`.

Avec Docker :

```bash
docker compose up --build -d
docker compose exec ollama ollama pull llama3.1:8b
# interface : http://localhost:8501 · API : http://localhost:8000/docs
```

<details>
<summary><b>Routes de l'API</b></summary>

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | État, modèles configurés, OCR disponible |
| `GET` | `/models` | Modèles disponibles (local, et API si la clé est configurée) |
| `POST` | `/dossiers` | Dépôt de pièces ou d'archives zip, renvoie le manifeste |
| `GET` · `DELETE` | `/dossiers/{id}` | Manifeste d'un dossier · suppression des fichiers et de l'index |
| `POST` | `/dossiers/{id}/search` | Recherche, filtrable par type de pièce |
| `POST` | `/dossiers/{id}/ask` | Réponse citée et contrôlée |
| `POST` · `GET` | `/dossiers/{id}/analysis` | Lance l'analyse en arrière-plan · progression et rapport |
| `POST` | `/dossiers/{id}/methodology` | Modifie la méthodologie selon une demande en français |
| `POST` | `/dossiers/{id}/methodology/undo` | Annule la dernière modification |
| `POST` | `/chat` | Assistant : dossier, analyse, base de connaissances N7 |

</details>

## Structure du projet

| Chemin | Contenu |
|---|---|
| `src/rfp_engine/ingestion/` | Lecteurs PDF, Word, Excel et OCR, classement des pièces, découpage, extraction sûre des zips |
| `src/rfp_engine/retrieval/` | Qdrant, BM25, fusion RRF et reranker |
| `src/rfp_engine/analysis/` | Fiche du marché, risques, chiffrage, score go / no-go, méthodologie, résumé pour l'assistant |
| `src/rfp_engine/synthesis/` | Réponses citées et contrôlées, assistant, appels aux modèles |
| `src/rfp_engine/domain/` | Règles de N7 : prix du JEH, filières, capacité des équipes |
| `src/rfp_engine/ui/` | Interface Streamlit aux couleurs et au logo de N7 Consulting |
| `src/rfp_engine/api/` | API FastAPI |
| `src/rfp_engine/evaluation/` | Banc de mesure du retrieval |
| `tests/` | 157 tests, avec des modèles factices : quelques secondes, sans téléchargement |
| `docs/` | [Architecture](docs/ARCHITECTURE.md) et [protocole d'évaluation](docs/EVALUATION.md) |

## Données et confidentialité

- **Les dossiers restent sur la machine** : fichiers dans `data/dossiers/` et index Qdrant en local, jamais versionnés.
- **En mode local** (Ollama), rien ne sort de la machine. C'est le mode à utiliser pour un cahier des charges privé.
- **En mode API**, les extraits utiles à chaque question partent chez le fournisseur choisi. Les offres gratuites, comme la version gratuite de Nemotron, peuvent conserver les échanges : elles sont réservées aux marchés publics.
- **Les données internes de N7** (études passées, historique, profils) restent dans `data/private/`, exclu du dépôt.

## Ce que ce n'est pas

Ce n'est pas un rédacteur de réponses : l'outil prépare la décision et la trame, l'équipe écrit le mémoire technique et signe. Ce n'est pas non plus un avis juridique : il signale les clauses à risque, il ne les interprète pas.

## Limites

- L'évaluation chiffrée porte sur la recherche. Les fiches et les réponses ne sont pas encore notées sur un jeu de dossiers complets.
- Une pièce au format inhabituel, comme une note de besoin d'un client privé, n'est pas toujours classée : la fiche du marché reste alors incomplète.
- Avec un modèle gratuit, une analyse peut prendre plus de dix minutes.
- L'interface n'a pas d'authentification : elle se déploie sur un réseau de confiance.

## Développement

```bash
uv run pytest -q                 # 157 tests rapides
uv run ruff check src tests
make eval TAG=mon-essai          # évaluation du retrieval avec les vrais modèles
```

Commits atomiques, tests et lint passés avant chaque push, intégration continue sur GitHub Actions.

## Licence

[MIT](LICENSE). Projet développé pour N7 Consulting, Junior-Entreprise de l'ENSEEIHT.
