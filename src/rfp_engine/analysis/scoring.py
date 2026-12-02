"""Chiffrage et décision go / no-go, sans LLM : chaque point du score est justifié.

Trois axes, choisis par le bureau de N7 : risques CNJE et juridiques, chances de gagner,
rentabilité. Un risque bloquant impose un no-go tant qu'il n'est pas levé.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from rfp_engine.analysis.facts import Fact
from rfp_engine.analysis.risks import RiskFinding
from rfp_engine.domain import n7

Verdict = Literal["GO", "GO sous conditions", "NO-GO"]
SEVERITY_PENALTY = {"bloquant": 50, "majeur": 15, "mineur": 5}
MIN_PLAUSIBLE_BUDGET = 1000  # € HT


@dataclass(frozen=True)
class WorkPackage:
    title: str
    filiere: str
    jeh: int
    sources: tuple[str, ...] = ()


@dataclass
class Pricing:
    packages: list[WorkPackage]
    total_jeh: int
    price_ht: int
    weeks: float | None
    consultants: int | None
    team: dict[str, int]
    budget_ht: float | None
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Factor:
    label: str
    delta: int


@dataclass
class Axis:
    name: str
    score: int
    factors: list[Factor]


@dataclass
class Decision:
    verdict: Verdict
    axes: list[Axis]
    blocking: list[str]
    days_left: int | None

    @property
    def overall(self) -> int:
        return round(sum(a.score for a in self.axes) / len(self.axes))


def _number(fact: Fact | None) -> float | None:
    """Valeur chiffrée d'un champ, ignorée si le chiffre est introuvable dans ses sources :
    un chiffre non vérifié ne doit jamais peser dans la décision."""
    if fact is None or fact.unverified or not isinstance(fact.value, float):
        return None
    return fact.value


def _clamp(value: int) -> int:
    return max(0, min(100, value))


def build_pricing(packages: Sequence[WorkPackage], facts: dict[str, Fact]) -> Pricing:
    total = sum(p.jeh for p in packages)
    weeks = _number(facts.get("delai_semaines"))
    budget = _number(facts.get("budget_ht"))
    if budget is not None and budget < MIN_PLAUSIBLE_BUDGET:
        budget = None  # « 1 » lu dans un bordereau vide n'est pas un budget
    consultants = n7.consultants_needed(total, weeks) if total else None
    team: dict[str, int] = {}
    for p in packages:
        team[p.filiere] = team.get(p.filiere, 0) + p.jeh
    # répartition des intervenants au prorata de la charge de chaque filière
    staffing = {
        f: max(1, round((consultants or 1) * jeh / total)) for f, jeh in team.items()
    } if total else {}
    notes = []
    if weeks:
        notes.append(
            f"Capacité : {consultants} intervenant(s) × {weeks:g} semaine(s) × "
            f"{n7.JEH_PER_CONSULTANT_WEEK} JEH/semaine ≥ {total} JEH."
        )
    else:
        notes.append("Délai d'exécution non trouvé : le nombre d'intervenants n'est pas calculé.")
    return Pricing(
        packages=list(packages),
        total_jeh=total,
        price_ht=n7.price_ht(total),
        weeks=weeks,
        consultants=consultants,
        team=staffing,
        budget_ht=budget,
        notes=notes,
    )


def days_until(fact: Fact | None, today: date) -> int | None:
    if not fact or not isinstance(fact.value, str):
        return None
    try:
        return (date.fromisoformat(fact.value) - today).days
    except ValueError:
        return None


def _risk_axis(risks: Sequence[RiskFinding]) -> Axis:
    factors = [Factor(f"{r.title} ({r.severity})", -SEVERITY_PENALTY[r.severity]) for r in risks]
    if not factors:
        factors = [Factor("Aucune clause à risque détectée", 0)]
    return Axis("Risques CNJE et juridiques", _clamp(100 + sum(f.delta for f in factors)), factors)


def _allows_negotiation(text: str) -> bool:
    if re.search(r"\b(sans|pas de|aucune) n[ée]gociation", text, re.IGNORECASE):
        return False
    return bool(re.search(r"\b(oui|possible|r[ée]serve|n[ée]goci)", text, re.IGNORECASE))


def _chances_axis(facts: dict[str, Fact], filieres: Sequence[n7.FiliereMatch], days_left: int | None) -> Axis:
    factors: list[Factor] = []
    price_weight = _number(facts.get("poids_prix"))
    if price_weight is not None:
        if price_weight >= 40:
            factors.append(Factor(f"Le prix pèse {price_weight:g} % : le tarif d'une JE est un atout", 15))
        elif price_weight <= 20:
            factors.append(Factor(f"Le prix ne pèse que {price_weight:g} % : tout se joue sur la technique", -5))
    if filieres and filieres[0].score >= 5:
        factors.append(Factor(f"Sujet au cœur de la filière {filieres[0].code}", 15))
    elif filieres:
        factors.append(Factor(f"Lien faible avec la filière {filieres[0].code}", 0))
    else:
        factors.append(Factor("Aucune filière N7 ne correspond clairement", -20))
    if days_left is not None:
        if days_left < 0:
            factors.append(Factor("Date limite dépassée", -50))
        elif days_left < 5:
            factors.append(Factor(f"Seulement {days_left} jour(s) pour répondre", -25))
        elif days_left < 10:
            factors.append(Factor(f"{days_left} jours pour répondre : calendrier serré", -10))
        else:
            factors.append(Factor(f"{days_left} jours pour préparer la réponse", 5))
    negotiation = facts.get("negociation")
    if negotiation and isinstance(negotiation.value, str) and _allows_negotiation(negotiation.value):
        factors.append(Factor("Négociation possible après le dépôt", 5))
    return Axis("Chances de gagner", _clamp(50 + sum(f.delta for f in factors)), factors)


def _profitability_axis(pricing: Pricing) -> Axis:
    factors: list[Factor] = []
    if pricing.total_jeh == 0:
        factors.append(Factor("Charge non estimée", -10))
    elif pricing.total_jeh < n7.MIN_VIABLE_JEH:
        factors.append(Factor(f"Étude très courte ({pricing.total_jeh} JEH) : coût de réponse élevé", -30))
    else:
        factors.append(Factor(f"Charge estimée : {pricing.total_jeh} JEH soit {pricing.price_ht:,} € HT".replace(",", " "), 0))
    if pricing.consultants is not None:
        if pricing.consultants > n7.MAX_CONSULTANTS:
            factors.append(Factor(f"{pricing.consultants} intervenants nécessaires dans le délai : trop pour une étude JE", -30))
        elif pricing.consultants <= 2:
            factors.append(Factor(f"{pricing.consultants} intervenant(s) suffisent : pilotage simple", 10))
    if pricing.budget_ht:
        ratio = pricing.budget_ht / max(1, pricing.price_ht)
        if ratio >= 1:
            factors.append(Factor(f"Budget annoncé ({pricing.budget_ht:,.0f} € HT) supérieur au chiffrage".replace(",", " "), 20))
        elif ratio < 0.7:
            factors.append(Factor(f"Budget annoncé ({pricing.budget_ht:,.0f} € HT) inférieur au chiffrage".replace(",", " "), -25))
    return Axis("Rentabilité", _clamp(60 + sum(f.delta for f in factors)), factors)


def decide(
    facts: dict[str, Fact],
    risks: Sequence[RiskFinding],
    filieres: Sequence[n7.FiliereMatch],
    pricing: Pricing,
    today: date,
) -> Decision:
    days_left = days_until(facts.get("date_limite_iso"), today)
    axes = [_risk_axis(risks), _chances_axis(facts, filieres, days_left), _profitability_axis(pricing)]
    blocking = [r.title for r in risks if r.severity == "bloquant"]
    if days_left is not None and days_left < 0:
        blocking.append("Date limite de remise dépassée")
    mean = sum(a.score for a in axes) / len(axes)
    verdict: Verdict
    if blocking:
        verdict = "NO-GO"
    elif mean >= 65:
        verdict = "GO"
    elif mean >= 45:
        verdict = "GO sous conditions"
    else:
        verdict = "NO-GO"
    return Decision(verdict=verdict, axes=axes, blocking=blocking, days_left=days_left)


def clamp_jeh(value: object) -> int:
    """JEH d'un lot de travail proposé par le LLM, borné à une valeur plausible."""
    try:
        jeh = math.ceil(float(str(value).replace(",", ".")))
    except ValueError:
        return 0
    return max(0, min(jeh, 60))
