"""Export du dossier d'avant-vente en Markdown (lisible tel quel, convertible en PDF ou Word)."""

from __future__ import annotations

import copy
from typing import Any

from rfp_engine.analysis.facts import INTERNAL_KEYS
from rfp_engine.analysis.pricing import PILOTING_LABEL
from rfp_engine.domain.n7 import JEH_PRICE_HT, structure_fee_ht


def _euros(value: float) -> str:
    return f"{value:,.0f} €".replace(",", " ")


def _sources(item: dict[str, Any]) -> str:
    locations = sorted({s["location"] for s in item.get("sources", [])})
    return f" _(source : {' ; '.join(locations)})_" if locations else ""


def normalize(report: dict[str, Any]) -> dict[str, Any]:
    """Complète un rapport produit par une version précédente (chiffrage sans fourchette)."""
    if "quote" in report:  # première version, au format devis
        quote = report.pop("quote")
        if quote and "methodology" not in report:
            report["methodology"] = quote
    if report.get("methodology"):  # champs ajoutés après coup
        method = report["methodology"]
        for key, default in (("summary", ""), ("context", ""), ("deliverables", ""), ("assumptions", []),
                             ("warnings", []), ("milestones", []), ("consultants", 1)):
            method.setdefault(key, default)
    pricing = report.setdefault("pricing", {})
    report.setdefault("legacy", "piloting_jeh" not in pricing)
    total, price = pricing.get("total_jeh", 0), pricing.get("price_ht", 0)
    for key, default in (("jeh_low", total), ("jeh_high", total), ("price_low_ht", price),
                         ("price_high_ht", price), ("piloting_jeh", 0)):
        pricing.setdefault(key, default)
    pricing.setdefault("structure_fee_ht", structure_fee_ht(price))
    pricing.setdefault("total_ht", price + pricing["structure_fee_ht"])
    pricing.setdefault("excluded", [])
    pricing.setdefault("packages", [])
    for package in pricing["packages"]:
        package.setdefault("complexity", "—")
    return report


def to_markdown(manifest: dict[str, Any], report: dict[str, Any]) -> str:
    report = normalize(copy.deepcopy(report))  # l'export ne modifie pas le rapport reçu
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
        (
            f"{pricing['jeh_low']} à {pricing['jeh_high']} JEH (estimation centrale {pricing['total_jeh']}) · "
            f"{_euros(pricing['price_low_ht'])} à {_euros(pricing['price_high_ht'])} HT"
            + (f" · {pricing['consultants']} intervenant(s)" if pricing.get("consultants") else "")
        ),
        "",
        "| Tâche | Complexité | Filière | JEH | Montant HT |",
        "|---|---|---|---:|---:|",
    ]
    lines += [
        f"| {p['title']} | {p['complexity']} | {p['filiere']} | {p['jeh']} | {_euros(p['jeh'] * JEH_PRICE_HT)} |"
        for p in pricing["packages"]
    ]
    if pricing["piloting_jeh"]:
        lines.append(
            f"| {PILOTING_LABEL} | forfait | Chef de projet | {pricing['piloting_jeh']} | "
            f"{_euros(pricing['piloting_jeh'] * JEH_PRICE_HT)} |"
        )
    lines += [
        "",
        (
            f"Prestation : {_euros(pricing['price_ht'])} HT · frais de structure (5 %) : "
            f"{_euros(pricing['structure_fee_ht'])} HT · **montant total : {_euros(pricing['total_ht'])} HT**"
        ),
        "",
        *[f"- {note}" for note in pricing["notes"]],
        "",
        "## Réponse à préparer",
        "",
    ]
    lines += [f"- **{r['category']}** : {r['text']}" for r in report["recommendations"]]
    lines += ["", "## Pièces à rendre", ""]
    lines += [f"- [ ] {item['piece']}" for item in report["checklist"]]
    if report.get("warnings"):
        lines += ["", "## Limites de l'analyse", "", *[f"- {w}" for w in report["warnings"]]]
    return "\n".join(lines) + "\n"
