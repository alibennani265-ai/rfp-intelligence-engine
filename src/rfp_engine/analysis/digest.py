"""Résumé de l'analyse d'avant-vente, donné à l'assistant comme sources citables.

L'assistant peut ainsi répondre sur tout ce qui entoure l'appel d'offres : la décision et ses
raisons, les risques, le chiffrage, l'équipe et la méthodologie proposée (dans sa dernière
version, retouches comprises), en plus des extraits du dossier.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from rfp_engine.analysis.facts import INTERNAL_KEYS

ANALYSIS_DOC_TYPE = "analysis"
ANALYSIS_LABEL = "Analyse de l'outil"
MAX_DIGEST_CHARS = 2_200


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def _hit(key: str, title: str, lines: Sequence[str]) -> dict[str, Any]:
    return {
        "id": f"analyse#{key}",
        "text": _clip("\n".join([title, *lines]), MAX_DIGEST_CHARS),
        "section": title,
        "score": 1.0,
        "metadata": {"source_file": "Analyse d'avant-vente", "doc_type": ANALYSIS_DOC_TYPE,
                     "type_label": ANALYSIS_LABEL},
    }


def _euros(value: float) -> str:
    return f"{value:,.0f} €".replace(",", " ")


def _decision(report: Mapping[str, Any]) -> dict[str, Any]:
    decision, pricing = report["decision"], report.get("pricing") or {}
    lines = [f"Recommandation : {decision['verdict']} ({decision.get('overall', '?')}/100)."]
    if decision.get("blocking"):
        lines.append("Points bloquants : " + " ; ".join(decision["blocking"]) + ".")
    for axis in decision.get("axes", []):
        reasons = " ; ".join(f"{f['label']} ({f['delta']:+d})" for f in axis.get("factors", []))
        lines.append(f"{axis['name']} : {axis['score']}/100. {reasons}")
    risks = [f"{r['title']} ({r['severity']}) : {r['mitigation']}" for r in report.get("risks", [])]
    lines.append("Risques détectés : " + (" ; ".join(risks) if risks else "aucun."))
    if pricing:
        team = ", ".join(f"{n} × {code}" for code, n in (pricing.get("team") or {}).items())
        total = pricing.get("total_ht", pricing.get("price_ht", 0))
        lines.append(
            f"Chiffrage : {pricing.get('total_jeh')} JEH (fourchette {pricing.get('jeh_low')} à "
            f"{pricing.get('jeh_high')}), prestation {_euros(pricing.get('price_ht', 0))} HT, total "
            f"{_euros(total)} HT frais de structure compris. Équipe : {team or 'non déterminée'}."
        )
    return _hit("decision", "Décision go / no-go, risques et chiffrage", lines)


def _facts(report: Mapping[str, Any]) -> dict[str, Any] | None:
    lines = [
        f"{f['label']} : {_clip(f['display'], 240)}"
        for f in report.get("facts", [])
        if f.get("found") and f["key"] not in INTERNAL_KEYS
    ]
    return _hit("fiche", "Fiche du marché", lines) if lines else None


def _methodology(method: Mapping[str, Any]) -> dict[str, Any]:
    duration = f"{method.get('weeks')} semaines, kick-off et closing compris"
    lines = [f"{method['title']} : {method.get('jeh')} JEH, {duration}."]
    for milestone in method.get("milestones", []):
        for phase in milestone.get("phases", []):
            items = " ; ".join(
                f"{i.get('code', '')} {i['title']} ({i['jeh']} JEH, {i.get('weeks_label', '')}) : "
                + " / ".join(i.get("points", []))
                for i in phase.get("items", [])
            )
            lines.append(f"Phase {phase.get('number', '')} · {phase['title']} : {items}")
    if method.get("assumptions"):
        lines.append("Hypothèses : " + " ; ".join(method["assumptions"]))
    return _hit("methodologie", "Méthodologie proposée", lines)


def digest(report: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Extraits « Analyse de l'outil » d'un rapport : décision, fiche, méthodologie."""
    if not report or "decision" not in report:
        return []
    hits = [_decision(report), _facts(report)]
    method = report.get("methodology") or report.get("quote")
    if method:
        hits.append(_methodology(method))
    return [h for h in hits if h]
