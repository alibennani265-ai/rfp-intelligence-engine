# Architecture et choix d'ingénierie

## 1. Ingestion d'un dossier

`ingestion/dossier.py` charge un répertoire ou une archive et produit un manifeste.

- **Extraction sûre des archives.** Les chemins sortant du répertoire cible (`../`, chemins
  absolus) et les liens symboliques sont refusés ; une archive de plus de 1 000 fichiers, de
  plus de 1 Go décompressé ou compressée plus de 200 fois est rejetée (bombe de décompression) ;
  deux niveaux de zips imbriqués au plus. Les noms de fichiers des zips Windows sont réparés
  (UTF-8 stocké sans le drapeau UTF-8).
- **Lecteurs** (`loaders.py`). PDF page par page avec suppression des en-têtes et pieds de page
  répétés et des lignes de sommaire ; une page de moins de 40 caractères est rendue en image
  (`pdftoppm`, 300 dpi) puis passée à Tesseract (`fra`). DOCX : paragraphes et tableaux dans
  l'ordre du document. XLSX : une page par feuille. DOC : `textutil` (macOS), `antiword` ou
  LibreOffice, le premier disponible. Un fichier illisible ne fait pas échouer le dossier : il
  apparaît dans le manifeste avec son statut (`partial`, `empty`, `unsupported`, `duplicate`).
- **Doublons.** Une même pièce déposée deux fois (même empreinte SHA-256) n'est indexée qu'une fois.

## 2. Classement et priorité des pièces

`doc_types.py` déduit le type d'une pièce de son nom (`0_RC_…`, `Liste_QR_…`,
`Bordereau_modif_DCE_…`), puis à défaut de sa première page (« Règlement de la consultation »).
Le piège classique est géré : un « bordereau de modification » est une modification du DCE,
pas un bordereau de prix. La date est lue dans le nom (`…_181126.pdf` → 18/11/2026).

Priorité en cas de contradiction : Q&R et modifications du DCE (5) > RC (4) > CCAP, CCTP,
CCP (3) > AE, bordereau de prix (2) > formulaires, annexes (1). Elle est transmise au LLM avec
chaque extrait, et le service ajoute systématiquement les meilleurs extraits Q&R et avenants à
chaque question : une réponse ne peut pas citer une règle sans voir sa correction.

## 3. Découpage et identifiants

`chunking.py` découpe le texte continu d'une pièce en blocs de 600 à 1 300 caractères selon la
longueur de la pièce, en coupant de préférence juste avant un titre d'article. Chaque bloc
garde sa page de début et de fin et son identifiant `<dossier>/<pièce>#<n>`, unique dans le
dossier. L'identifiant du point Qdrant en dérive (UUID v5) : réindexer remplace au lieu de
dupliquer, et la fusion RRF ne confond plus deux blocs « RFP-001 » de fichiers différents.

**En-tête contextuel.** Le texte indexé (encodeur, BM25, reranker) est précédé de la pièce, de
la page et de la section : « 60 % » isolé devient « Questions / réponses — Liste_QR.pdf — p. 3
— Question 3 ». Le texte affiché et cité reste le texte brut.

## 4. Recherche

`retrieval/vector_store.py` :

1. **Dense** : `BAAI/bge-m3` (1024 dimensions, multilingue), Qdrant en mode local, cosinus.
2. **Lexical** : BM25 Okapi avec une tokenisation française (accents repliés, mots vides,
   pluriels), indispensable pour les sigles et références exactes (`CCAG-PI`, `DC4`, `JEH`).
3. **Fusion RRF** : `score(d) = Σ 1 / (60 + rang(d))`, sans calibrage des scores.
4. **Reranking** : `BAAI/bge-reranker-v2-m3`, multilingue. Mesure à l'appui (`reports/`), le
   cross-encoder anglais `ms-marco-MiniLM-L-6-v2` dégradait le classement en français.

L'index BM25 est rechargé depuis Qdrant par pagination complète (l'ancien `scroll(limit=2000)`
tronquait les grandes collections sans erreur). Les modèles sont chargés une fois par processus
et partagés entre dossiers.

## 5. Réponse

`synthesis/answering.py` numérote les extraits avec pièce, page, section, date et priorité. Le
prompt impose une citation `[n]` par affirmation, la recopie exacte des chiffres, la règle de
priorité et une formule d'abstention. Après génération, trois contrôles sans LLM :

- citations hors de la liste fournie ;
- chiffres de la réponse introuvables dans les extraits cités (`50 000` = `50000`) ;
- abstention explicite.

`grounded` n'est vrai que si la réponse cite au moins un extrait et passe les deux premiers
contrôles. La fenêtre de contexte d'Ollama est fixée à 8 192 tokens : par défaut, Ollama tronque
silencieusement le prompt.

## 6. Exécution locale et confidentialité

Les dossiers clients peuvent être sous accord de confidentialité : tout tourne en local
(Ollama + `llama3.1:8b` quantifié, ~5 Go ; `bge-m3`, ~2,2 Go ; reranker, ~2,3 Go), sur un
MacBook Air. Tout modèle LiteLLM peut remplacer Ollama, au prix de cette garantie.

## 7. Tests et déploiement

Les tests du moteur utilisent des modèles factices déterministes (`tests/fakes.py`) : la suite
tourne en quelques secondes, sans téléchargement, en local comme en CI. L'image Docker est
construite en deux étapes avec uv (dépendances figées par `uv.lock`), torch en version CPU sous
Linux, utilisateur non root, et embarque Tesseract, Poppler et antiword.
