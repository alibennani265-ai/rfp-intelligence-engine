"""Chiffrage d'une étude : calculé et justifié, jamais deviné par le modèle.

Le LLM ne fait qu'une chose : lister les tâches techniques du cahier des charges et leur
complexité. Le reste est déterministe :
- charge par complexité (simple 1 JEH, moyenne 2, complexe 4) ;
- filière déduite du vocabulaire de la tâche (SN, 3EA, MF2E), sinon filière du dossier ;
- comme dans les devis N7 : un JEH de cadrage et un JEH de rapport final et restitution ; la
  rédaction, les présentations et les réunions y sont rattachées, jamais chiffrées à part ;
- frais de structure de 5 % de la prestation HT, obligatoires ;
- fourchette basse / haute, équipe bornée par le délai, comparaison à l'historique N7.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from rfp_engine.domain import n7

Complexity = Literal["simple", "moyenne", "complexe"]
JEH_BY_COMPLEXITY: dict[str, int] = {"simple": 1, "moyenne": 2, "complexe": 4}
RANGE_LOW, RANGE_HIGH = 0.8, 1.3
HISTORY_ALERT_RATIO = 2.5
PILOTING_LABEL = "Cadrage, rapport final et restitution"
_SUPPORT_TASK = re.compile(
    r"\b(r[ée]daction|r[ée]diger|rapports?|note de synth[èe]se|pr[ée]sentations?|powerpoint|"
    r"r[ée]unions?|restitutions?|comit[ée]s?|comptes?[- ]rendus?|livrables? word|mise en forme)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Task:
    title: str
    complexity: Complexity
    sources: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkPackage:
    title: str
    filiere: str
    jeh: int
    complexity: str = "moyenne"
    sources: tuple[str, ...] = ()


@dataclass
class Pricing:
    packages: list[WorkPackage]
    piloting_jeh: int
    total_jeh: int
    jeh_low: int
    jeh_high: int
    price_ht: int
    weeks: float | None
    consultants: int | None
    team: dict[str, int]
    budget_ht: float | None
    notes: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)

    @property
    def structure_fee_ht(self) -> int:
        return n7.structure_fee_ht(self.price_ht)

    @property
    def total_ht(self) -> int:
        """Montant total HT : prestation et frais de structure."""
        return self.price_ht + self.structure_fee_ht

    @property
    def price_low_ht(self) -> int:
        return n7.price_ht(self.jeh_low)

    @property
    def price_high_ht(self) -> int:
        return n7.price_ht(self.jeh_high)


def _euros(value: float) -> str:
    return f"{value:,.0f} €".replace(",", " ")


def is_support_task(title: str) -> bool:
    """Rédiger, présenter, se réunir : du pilotage, pas un lot technique."""
    return bool(_SUPPORT_TASK.search(title))


def assign_filiere(title: str, default: str) -> str:
    """Filière dont le vocabulaire domine la tâche ; à égalité, celle du dossier l'emporte."""
    scores = {m.code: m.score for m in n7.match_filieres(title)}
    if not scores:
        return default
    best = max(scores, key=lambda code: (scores[code], code == default))
    return default if scores.get(default, 0) >= scores[best] else best


def parse_complexity(value: Any) -> Complexity:
    text = str(value or "").lower()
    if text.startswith(("complex", "élev", "elev", "fort", "haut")):
        return "complexe"
    if text.startswith(("simpl", "faibl", "bas")):
        return "simple"
    return "moyenne"


def _team(packages: Sequence[WorkPackage], consultants: int) -> dict[str, int]:
    """Au moins un intervenant par filière mobilisée, le reste au prorata de la charge."""
    load: dict[str, int] = {}
    for p in packages:
        load[p.filiere] = load.get(p.filiere, 0) + p.jeh
    team = dict.fromkeys(load, 1)
    for _ in range(max(0, consultants - len(team))):
        busiest = max(load, key=lambda f: load[f] / team[f])
        team[busiest] += 1
    return team


def build_pricing(
    tasks: Sequence[Task],
    *,
    weeks: float | None,
    budget_ht: float | None,
    main_filiere: str,
    history: Mapping[str, Any] | None = None,
) -> Pricing:
    excluded = [t.title for t in tasks if is_support_task(t.title)]
    packages = [
        WorkPackage(
            title=t.title,
            filiere=assign_filiere(t.title, main_filiere),
            jeh=JEH_BY_COMPLEXITY[t.complexity],
            complexity=t.complexity,
            sources=t.sources,
        )
        for t in tasks
        if not is_support_task(t.title)
    ]
    technical = sum(p.jeh for p in packages)
    piloting = n7.FRAMING_JEH + n7.CLOSING_JEH if technical else 0
    total = technical + piloting
    notes: list[str] = []

    consultants = None
    team: dict[str, int] = {}
    if packages:
        needed = n7.consultants_needed(total, weeks) or 1
        team = _team(packages, max(needed, len({p.filiere for p in packages})))
        consultants = sum(team.values()) if weeks else None
        if weeks:
            notes.append(
                f"Équipe : {total} JEH en {weeks:g} semaines, à environ "
                f"{n7.JEH_PER_CONSULTANT_WEEK} JEH par intervenant et par semaine."
            )
            if needed > n7.MAX_CONSULTANTS:
                notes.append(
                    f"La charge demanderait {needed} intervenants : au-delà de ce qu'une JE pilote "
                    "sereinement, à négocier (délai ou périmètre)."
                )
        else:
            notes.append("Délai non trouvé : l'équipe indiquée est le minimum, une personne par filière.")
    if excluded:
        notes.append(f"Rattaché au {PILOTING_LABEL.lower()} : {', '.join(excluded)}.")
    if total:
        prestation = n7.price_ht(total)
        fee = n7.structure_fee_ht(prestation)
        notes.append(
            f"Frais de structure ({round(n7.STRUCTURE_FEE_RATE * 100)} % de la prestation, obligatoires) : "
            f"{_euros(fee)} HT, soit {_euros(prestation + fee)} HT au total."
        )

    if history and total:
        bu = next(iter(n7.business_units_for([main_filiere])), None)
        reference = (history.get("par_bu") or {}).get(bu) or history.get("jeh_moyen")
        if reference:
            ratio = total / float(reference)
            label = f"une étude {bu}" if bu and (history.get("par_bu") or {}).get(bu) else "une étude N7"
            notes.append(f"Historique N7 : {float(reference):.0f} JEH en moyenne pour {label}.")
            if ratio >= HISTORY_ALERT_RATIO:
                notes.append("Estimation nettement au-dessus de l'historique : vérifier le périmètre.")

    return Pricing(
        packages=packages,
        piloting_jeh=piloting,
        total_jeh=total,
        jeh_low=max(1, round(total * RANGE_LOW)) if total else 0,
        jeh_high=math.ceil(total * RANGE_HIGH) if total else 0,
        price_ht=n7.price_ht(total),
        weeks=weeks,
        consultants=consultants,
        team=team,
        budget_ht=budget_ht,
        notes=notes,
        excluded=excluded,
    )
