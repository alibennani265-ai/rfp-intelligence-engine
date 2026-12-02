"""Export du dossier d'avant-vente en Markdown (lisible tel quel, convertible en PDF ou Word)."""

from __future__ import annotations

from typing import Any

from rfp_engine.analysis.facts import INTERNAL_KEYS
from rfp_engine.domain.n7 import JEH_PRICE_HT


def _euros(value: float) -> str:
    return f"{value:,.0f} €".replace(",", " ")


def _sources(item: dict[str, Any]) -> str:
    locations = sorted({s["location"] for s in item.get("sources", [])})
    return f" _(source : {' ; '.join(locations)})_" if locations else ""


def to_markdown(manifest: dict[str, Any], report: dict[str, Any]) -> str:
    decision = report["decision"]
    pricing = report["pricing"]
    lines = [
        f"# Dossier d'avant-vente : {manifest.get('name', report['dossier_id'])}",
        "",
        (
            f"Analyse du {report['generated_at'][:10]} · modèle `{report['model']}` · "
            f"{manifest.get('n_documents', '?')} pièces lues"
        ),
        "",
        f"## Décision : {decision['verdict']} ({decision['overall']}/100)",
        "",
    ]
    if report.get("summary"):
        lines += [report["summary"], ""]
    if decision["blocking"]:
        lines += ["**Points bloquants :** " + " ; ".join(decision["blocking"]), ""]
    for axis in decision["axes"]:
        lines.append(f"- **{axis['name']}** : {axis['score']}/100")
        lines += [f"  - {f['label']} ({f['delta']:+d})" for f in axis["factors"]]
    lines += ["", "## Fiche du marché", ""]
    for fact in report["facts"]:
        if fact["found"] and fact["key"] not in INTERNAL_KEYS:
            flag = " ⚠ chiffre à vérifier" if fact["unverified"] else ""
            lines.append(f"- **{fact['label']}** : {fact['display']}{_sources(fact)}{flag}")
    lines += ["", "## Risques", ""]
    if not report["risks"]:
        lines += ["Aucune clause à risque détectée.", ""]
    for risk in report["risks"]:
        where = " ; ".join(e["location"] for e in risk["evidence"])
        lines += [
            f"### [{risk['severity']}] {risk['title']}",
            "",
            f"{risk['why']} **Parade :** {risk['mitigation']}",
            "",
            f"_Où : {where}_",
            "",
        ]
    lines += [
        "## Chiffrage et équipe",
        "",
        f"{pricing['total_jeh']} JEH · {_euros(pricing['price_ht'])} HT"
        + (f" · {pricing['consultants']} intervenant(s)" if pricing.get("consultants") else ""),
        "",
        "| Lot de travail | Filière | JEH | Montant HT |",
        "|---|---|---:|---:|",
    ]
    lines += [
        f"| {p['title']} | {p['filiere']} | {p['jeh']} | {_euros(p['jeh'] * JEH_PRICE_HT)} |"
        for p in pricing["packages"]
    ]
    lines += ["", *[f"- {note}" for note in pricing["notes"]], "", "## Réponse à préparer", ""]
    lines += [f"- **{r['category']}** : {r['text']}" for r in report["recommendations"]]
    lines += ["", "## Pièces à rendre", ""]
    lines += [f"- [ ] {item['piece']}" for item in report["checklist"]]
    if report.get("warnings"):
        lines += ["", "## Limites de l'analyse", "", *[f"- {w}" for w in report["warnings"]]]
    return "\n".join(lines) + "\n"
