"""Client HTTP de l'API, utilisé par l'interface (aucune logique métier ici)."""

from __future__ import annotations

from typing import Any

import httpx


class ApiError(RuntimeError):
    """Erreur renvoyée par l'API, avec son message lisible."""


class ApiClient:
    def __init__(self, base_url: str, timeout_s: float = 600.0) -> None:
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout_s)

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(f"API injoignable ({exc.__class__.__name__}).") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise ApiError(str(detail))
        return response.json() if response.content else None

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def models(self) -> list[dict[str, Any]]:
        return self._request("GET", "/models")

    def dossiers(self) -> list[dict[str, Any]]:
        return self._request("GET", "/dossiers")

    def dossier(self, dossier_id: str) -> dict[str, Any]:
        return self._request("GET", f"/dossiers/{dossier_id}")

    def create_dossier(self, name: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/dossiers",
            data={"name": name},
            files=[("files", (filename, content)) for filename, content in files],
        )

    def delete_dossier(self, dossier_id: str) -> None:
        self._request("DELETE", f"/dossiers/{dossier_id}")

    def analysis(self, dossier_id: str) -> dict[str, Any]:
        return self._request("GET", f"/dossiers/{dossier_id}/analysis")

    def start_analysis(self, dossier_id: str, model: str | None) -> dict[str, Any]:
        return self._request("POST", f"/dossiers/{dossier_id}/analysis", json={"model": model})

    def edit_methodology(self, dossier_id: str, instruction: str, model: str | None) -> dict[str, Any]:
        return self._request(
            "POST", f"/dossiers/{dossier_id}/methodology", json={"instruction": instruction, "model": model}
        )

    def undo_methodology(self, dossier_id: str) -> dict[str, Any]:
        return self._request("POST", f"/dossiers/{dossier_id}/methodology/undo")

    def chat(
        self,
        question: str,
        history: list[dict[str, str]],
        dossier_id: str | None,
        model: str | None,
    ) -> dict[str, Any]:
        payload = {"question": question, "history": history, "dossier_id": dossier_id, "model": model}
        return self._request("POST", "/chat", json=payload)

    def ask(self, dossier_id: str, question: str, model: str | None) -> dict[str, Any]:
        return self._request(
            "POST", f"/dossiers/{dossier_id}/ask", json={"question": question, "model": model}
        )
