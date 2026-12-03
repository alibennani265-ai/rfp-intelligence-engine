#!/usr/bin/env bash
# Lance l'outil complet en une commande : l'API, puis l'interface dans le navigateur.
#   ./scripts/start.sh          Arrêt : Ctrl+C (arrête aussi l'API lancée par ce script)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/private
LOG=data/private/api.log

if curl -sf localhost:8000/health >/dev/null 2>&1; then
  echo "API déjà en marche sur le port 8000."
else
  echo "Démarrage de l'API (premier lancement : chargement des modèles, environ une minute)…"
  uv run uvicorn rfp_engine.api.main:app --port 8000 >"$LOG" 2>&1 &
  API_PID=$!
  trap 'echo; echo "Arrêt de l API."; kill "$API_PID" 2>/dev/null || true' EXIT
  for _ in $(seq 1 90); do
    curl -sf localhost:8000/health >/dev/null 2>&1 && break
    if ! kill -0 "$API_PID" 2>/dev/null; then
      echo "L'API s'est arrêtée. Dernières lignes de $LOG :"
      tail -20 "$LOG"
      exit 1
    fi
    sleep 1
  done
fi

curl -sf localhost:8000/health >/dev/null 2>&1 || { echo "L'API ne répond pas : voir $LOG"; exit 1; }
echo "API prête. L'interface s'ouvre sur http://localhost:8501 (Ctrl+C pour tout arrêter)."
uv run streamlit run app.py
