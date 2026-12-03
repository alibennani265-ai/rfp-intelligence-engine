"""Analyse d'avant-vente d'un dossier : fiche citée, risques, chiffrage, go / no-go,
recommandations et liste des pièces à rendre.

Le LLM n'intervient que là où il apporte quelque chose (extraire, découper la mission,
résumer) ; le chiffrage, le score et les recommandations sont calculés et justifiés.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from loguru import logger

from rfp_engine.analysis.facts import (
    GROUPS,
    Fact,
    Retriever,
    extract_group,
    facts_by_key,
    gather_sources,
    parse_json_object,
)
from rfp_engine.analysis.pricing import Pricing, Task, build_pricing, parse_complexity
from rfp_engine.analysis.quote import Quote, build_quote
from rfp_engine.analysis.risks import RiskFinding, detect_risks
from rfp_engine.analysis.scoring import Decision, decide, plausible_budget, weeks_of
from rfp_engine.domain import n7
from rfp_engine.synthesis.answering import LLM, to_sources

Progress = Callable[[str, float], None]

WORK_QUERIES = (
    "prestations attendues contenu de la mission actions à réaliser",
    "livrables attendus phases de l'étude",
)
TASKS_PROMPT = """Tu prépares le chiffrage d'une étude pour N7 Consulting, Junior-Entreprise d'ingénieurs.
Liste les tâches techniques demandées par le cahier des charges (3 à 8 tâches). N'inclus pas la
rédaction des rapports, les présentations, les réunions ni les restitutions : elles sont comptées
à part. Pour chaque tâche, indique sa complexité pour des étudiants ingénieurs :
- simple : quelques heures à une journée de travail (collecte, mise en forme de données) ;
- moyenne : une à deux semaines à temps partiel (analyse, calcul, modèle standard) ;
- complexe : plusieurs semaines (modélisation complète, développement, calage, optimisation).
Réponds uniquement par un objet JSON, intitulés courts (moins de 12 mots) :
{"taches": [{"intitule": "...", "complexite": "simple|moyenne|complexe", "sources": [1]}]}"""


@dataclass
class Recommendation:
    category: str
    text: str
    priority: int  # 1 : à traiter d'abord


@dataclass
class ChecklistItem:
    piece: str
    origin: str


@dataclass
class PresalesReport:
    dossier_id: str
    generated_at: str
    model: str
    facts: list[Fact]
    risks: list[RiskFinding]
    filieres: list[n7.FiliereMatch]
    pricing: Pricing
    decision: Decision
    recommendations: list[Recommendation]
    checklist: list[ChecklistItem]
    summary: str = ""
    warnings: list[str] = field(default_factory=list)
    quote: Quote | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["quote"] = self.quote.to_dict() if self.quote else None
        data["decision"]["overall"] = self.decision.overall
        data["pricing"]["structure_fee_ht"] = self.pricing.structure_fee_ht
        data["pricing"]["total_ht"] = self.pricing.total_ht
        data["pricing"]["price_low_ht"] = self.pricing.price_low_ht
        data["pricing"]["price_high_ht"] = self.pricing.price_high_ht
        for fact, raw in zip(self.facts, data["facts"], strict=True):
            raw["display"] = fact.display
            raw["found"] = fact.found
        return data


# ------------------------------------------------------------------ chiffrage


def list_tasks(retrieve: Retriever, llm: LLM) -> list[Task]:
    """Tâches techniques du cahier des charges et leur complexité (seul rôle du LLM ici)."""
    hits = gather_sources(retrieve, WORK_QUERIES)
    if not hits:
        return []
    sources = to_sources(hits)
    blocks = "\n\n".join(f"[{s.n}] ({s.location})\n{s.text}" for s in sources)
    messages = [
        {"role": "system", "content": TASKS_PROMPT},
        {"role": "user", "content": f"Extraits du cahier des charges :\n\n{blocks}"},
    ]
    try:
        data = parse_json_object(llm(messages))
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Liste des tâches impossible : {exc}")
        return []
    by_number = {s.n: s for s in sources}
    tasks = []
    for item in (data.get("taches") or data.get("lots") or [])[:10]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("intitule") or "").strip()
        if not title:
            continue
        refs = tuple(
            by_number[n].location for n in item.get("sources") or [] if isinstance(n, int) and n in by_number
        )
        tasks.append(Task(title=title[:120], complexity=parse_complexity(item.get("complexite")), sources=refs))
    return tasks


# ----------------------------------------------------------- recommandations


def _text(fact: Fact | None) -> str:
    return fact.display if fact and fact.found else ""


def recommend(
    facts: dict[str, Fact],
    risks: Sequence[RiskFinding],
    pricing: Pricing,
    decision: Decision,
) -> list[Recommendation]:
    recs: list[Recommendation] = []
    for risk in risks:
        category = "Point bloquant" if risk.severity == "bloquant" else "Vigilance"
        priority = 1 if risk.severity == "bloquant" else 2 if risk.severity == "majeur" else 3
        recs.append(Recommendation(category, f"{risk.title} : {risk.mitigation}", priority))

    if decision.days_left is not None and decision.days_left >= 0:
        recs.append(Recommendation(
            "Calendrier",
            f"Dépôt dans {decision.days_left} jour(s) : fixez une échéance interne trois jours avant "
            "et déposez au moins 24 h avant l'heure limite (les plateformes saturent).",
            1,
        ))
    if _text(facts.get("date_limite_questions")):
        recs.append(Recommendation(
            "Calendrier",
            f"Questions à l'acheteur avant : {_text(facts.get('date_limite_questions'))}. "
            "Posez-y tout point bloquant plutôt que de le deviner.",
            2,
        ))

    criteria = facts.get("criteres")
    criteria_text = _text(criteria).lower()
    if criteria and criteria.found:
        recs.append(Recommendation(
            "Mémoire technique",
            f"Construisez le mémoire technique dans l'ordre des critères notés ({_text(criteria)}) : "
            "une partie par critère, proportionnée à son poids.",
            1,
        ))
    if any(word in criteria_text for word in ("équipe", "equipe", "cv", "intervenant", "qualification")):
        recs.append(Recommendation(
            "Équipe",
            "L'équipe est notée : joignez les CV nominatifs des intervenants qui feront réellement l'étude.",
            2,
        ))
    if "délai" in criteria_text or "delai" in criteria_text:
        weeks = f"{pricing.weeks:g} semaines" if pricing.weeks else "le délai maximal"
        recs.append(Recommendation(
            "Délai",
            f"Le délai est noté et devient contractuel une fois écrit : proposez un délai tenable dans {weeks}, "
            f"compte tenu de {pricing.total_jeh} JEH et de la disponibilité des étudiants.",
            2,
        ))
    if pricing.total_jeh:
        team = ", ".join(f"{count} {code}" for code, count in pricing.team.items())
        price = f"{pricing.price_low_ht:,} à {pricing.price_high_ht:,} € HT".replace(",", " ")
        recs.append(Recommendation(
            "Chiffrage",
            f"Chiffrage indicatif : {pricing.jeh_low} à {pricing.jeh_high} JEH, soit {price} "
            f"(équipe : {team}). Validez-le avec le chef de projet, puis reportez exactement le même "
            "total dans l'acte d'engagement et le bordereau de prix.",
            2,
        ))
    variantes = _text(facts.get("variantes")).lower()
    if "interdit" in variantes or "pas autoris" in variantes or "ne sont pas" in variantes:
        recs.append(Recommendation(
            "Mémoire technique", "Variantes interdites : répondez strictement au cahier des charges.", 3
        ))
    recs.append(Recommendation(
        "Dépôt",
        "Avant le dépôt : relisez chaque pièce contre la liste ci-dessous, faites signer l'acte d'engagement "
        "par le président et conservez l'accusé de réception de la plateforme.",
        3,
    ))
    return sorted(recs, key=lambda r: r.priority)


def build_checklist(facts: dict[str, Fact], manifest: dict[str, Any]) -> list[ChecklistItem]:
    items: list[ChecklistItem] = []
    seen: set[str] = set()

    def add(piece: str, origin: str) -> None:
        key = piece.lower().strip(" .;")
        if key and key not in seen:
            seen.add(key)
            items.append(ChecklistItem(piece.strip(), origin))

    for key in ("pieces_candidature", "pieces_offre"):
        fact = facts.get(key)
        if fact and isinstance(fact.value, list):
            origin = fact.sources[0].location if fact.sources else fact.label
            for piece in fact.value:
                add(piece, origin)
    for doc in manifest.get("documents", []):
        if doc.get("candidate_form") and doc.get("status") != "duplicate":
            add(f"{doc['type_label']} à compléter et signer ({doc['filename']})", "Pièce du dossier")
    add("Mémoire technique structuré selon les critères de jugement", "Bonne pratique N7")
    return items


# ---------------------------------------------------------------- orchestration

SUMMARY_PROMPT = """Tu es le responsable commercial de N7 Consulting. À partir de l'analyse fournie
(JSON), écris pour le bureau une synthèse de 4 à 6 phrases : de quoi il s'agit, la décision
recommandée et pourquoi, les deux points à traiter en priorité. N'ajoute aucun chiffre absent de
l'analyse."""


def summarize(report: PresalesReport, llm: LLM) -> str:
    payload = {
        "decision": report.decision.verdict,
        "score": report.decision.overall,
        "bloquants": report.decision.blocking,
        "fiche": {f.label: f.display for f in report.facts if f.found},
        "risques": [f"{r.title} ({r.severity})" for r in report.risks],
        "chiffrage": {
            "jeh": f"{report.pricing.jeh_low} à {report.pricing.jeh_high}",
            "prix_ht": f"{report.pricing.price_low_ht} à {report.pricing.price_high_ht}",
        },
        "priorites": [r.text for r in report.recommendations[:3]],
    }
    messages = [
        {"role": "system", "content": SUMMARY_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    lines = [ln for ln in llm(messages).strip().splitlines() if not ln.lstrip().startswith("#")]
    return "\n".join(lines).strip()


def run_analysis(
    dossier_id: str,
    *,
    chunks: Sequence[dict[str, Any]],
    manifest: dict[str, Any],
    retrieve: Retriever,
    llm_json: LLM,
    llm_text: LLM,
    model: str,
    today: date | None = None,
    progress: Progress | None = None,
    history: dict[str, Any] | None = None,
) -> PresalesReport:
    today = today or date.today()

    def step(label: str, value: float) -> None:
        logger.info(f"Analyse {dossier_id} : {label} ({value:.0%})")
        if progress:
            progress(label, value)

    total_steps = len(GROUPS) + 4

    facts: list[Fact] = []
    errors: list[str] = []
    for i, group in enumerate(GROUPS):
        step(f"Fiche : {group.title.lower()}", i / total_steps)
        facts.extend(extract_group(group, retrieve, llm_json, errors))
    by_key = facts_by_key(facts)

    step("Risques CNJE et juridiques", len(GROUPS) / total_steps)
    risks = detect_risks(chunks)
    corpus = " ".join(c["text"] for c in chunks if (c.get("metadata") or {}).get("doc_type") in {"cctp", "ccp", "rc"})
    filieres = n7.match_filieres(corpus or " ".join(c["text"] for c in chunks))

    step("Chiffrage et équipe", (len(GROUPS) + 1) / total_steps)
    pricing = build_pricing(
        list_tasks(retrieve, llm_json),
        weeks=weeks_of(by_key),
        budget_ht=plausible_budget(by_key),
        main_filiere=filieres[0].code if filieres else "SN",
        history=history,
    )
    decision = decide(by_key, risks, filieres, pricing, today)

    report = PresalesReport(
        dossier_id=dossier_id,
        generated_at=datetime.now(UTC).isoformat(),
        model=model,
        facts=facts,
        risks=risks,
        filieres=filieres,
        pricing=pricing,
        decision=decision,
        recommendations=recommend(by_key, risks, pricing, decision),
        checklist=build_checklist(by_key, manifest),
    )
    if errors:
        report.warnings.append("Le modèle n'a pas pu traiter : " + " ; ".join(errors))
    if not pricing.packages:
        report.warnings.append("Tâches du cahier des charges non identifiées : chiffrage impossible.")
    missing = [f.label for f in facts if not f.found]
    if missing:
        report.warnings.append(f"Non trouvé dans le dossier : {', '.join(missing)}.")
    unverified = [f.label for f in facts if f.unverified]
    if unverified:
        report.warnings.append(f"Chiffres à vérifier dans la source : {', '.join(unverified)}.")

    step("Méthodologie et devis", (len(GROUPS) + 2) / total_steps)
    try:
        report.quote = build_quote(
            pricing=pricing, facts=by_key, manifest=manifest, retrieve=retrieve, llm=llm_json, today=today
        )
    except Exception as exc:  # noqa: BLE001 - le devis est un plus, pas une condition
        logger.exception("Méthodologie et devis impossibles")
        report.warnings.append(f"Méthodologie et devis non générés : {exc}")

    step("Synthèse", (len(GROUPS) + 3) / total_steps)
    try:
        report.summary = summarize(report, llm_text)
    except Exception as exc:  # noqa: BLE001 - la synthèse est un plus, pas une condition
        report.warnings.append(f"Synthèse non générée : {exc}")
    step("Terminé", 1.0)
    return report
