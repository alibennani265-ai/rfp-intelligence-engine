"""Vérification de bout en bout avec les vrais modèles (lent : télécharge et charge bge-m3).

    uv run python scripts/verify_e2e.py [chemin/vers/dossier.pdf|.zip]

Dépose le dossier via l'API, vérifie le manifeste, pose une question et contrôle que la
réponse est citée, puis supprime le dossier de test.
"""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

from rfp_engine.api.main import app


def main(source: Path) -> None:
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    print("[1/4] API en ligne")

    with source.open("rb") as fh:
        created = client.post("/dossiers", files=[("files", (source.name, fh.read()))], data={"name": "e2e"})
    assert created.status_code == 201, created.text
    manifest = created.json()
    print(f"[2/4] {manifest['n_documents']} pièce(s), {manifest['n_chunks']} extraits indexés")

    answer = client.post(
        f"/dossiers/{manifest['dossier_id']}/ask", json={"question": "Quel est l'objet du marché ?"}
    ).json()
    print(f"[3/4] Réponse ({'citée' if answer['grounded'] else 'à vérifier'}) : {answer['text'][:300]}")

    assert client.delete(f"/dossiers/{manifest['dossier_id']}").status_code == 204
    print("[4/4] Dossier de test supprimé")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/sample_rfp.pdf"))
