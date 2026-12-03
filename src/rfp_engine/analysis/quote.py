"""Méthodologie et proposition de chiffrage au format du devis N7 Consulting.

Le modèle rédige ce qui demande de comprendre le dossier : contexte, intitulés, découpage en
phases et trois points concrets par item. Les chiffres sont calculés, jamais rédigés :
- un item par tâche chiffrée, avec les JEH du chiffrage ;
- un JEH de cadrage en ouverture, un JEH de rapport final et restitution en clôture ;
- semaines planifiées selon l'équipe (1 JEH par intervenant et par semaine), précédées d'une
  semaine de kick-off et suivies d'une semaine de closing ;
- prestation, frais de structure de 5 %, TVA de 20 % et total TTC.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from loguru import logger

from rfp_engine.analysis.facts import Fact, Retriever, gather_sources, parse_json_object
from rfp_engine.analysis.pricing import Pricing
from rfp_engine.domain import n7
from rfp_engine.synthesis.answering import LLM, Source, to_sources, unverified_figures

QUOTE_QUERIES = (
    "contexte et objectif de l'étude, besoin de l'acheteur",
    "prestations attendues, contenu de la mission, méthodologie",
    "livrables attendus, rendus, réunions de suivi",
)
VALIDITY_DAYS = 30
MAX_POINTS = 3
MAX_POINT_CHARS = 320
PUBLIC_DOC_TYPES = {"rc", "ae", "ccap", "cctp", "ccp", "price_form"}
FRAMING_DEFAULT = "Cadrage et analyse de l'existant"
CLOSING_DEFAULT = "Rapport final et restitution"

QUOTE_PROMPT = """Tu rédiges la méthodologie d'une proposition de N7 Consulting, Junior-Entreprise de
l'ENSEEIHT, au format de son devis : des phases découpées en items ; chaque item a un intitulé
court et exactement trois points qui disent concrètement ce qui est fait et ce qui est remis.

On te donne des extraits du dossier et la liste numérotée des tâches chiffrées (T1, T2…).
Règles :
1. Chaque tâche devient exactement un item, repéré par son numéro dans "tache". N'ajoute aucun
   autre item : le cadrage et la restitution finale existent déjà, décris-les seulement dans
   "cadrage" et "restitution".
2. Regroupe les items en 1 à 4 phases, dans l'ordre de réalisation, avec des intitulés courts.
3. Un seul milestone, sauf si le dossier sépare des tranches ou des lots : un milestone par tranche
   ou par lot.
4. Les points sont propres au dossier : méthodes, données, outils, livrables, réunions, avec le
   vocabulaire du cahier des charges. Phrases nominales, sans « nous ». N'écris aucun chiffre,
   montant ni date qui ne figure pas dans les extraits.
5. "contexte" : 4 à 6 phrases sur l'acheteur, son besoin et l'objectif de l'étude.
   "resume" : les grands blocs de la mission en une ligne, séparés par des virgules.
   "livrables" : une phrase qui liste ce qui est remis.
   "remarques" : au plus 3 hypothèses de chiffrage ou points de périmètre à faire valider.
Réponds uniquement par un objet JSON :
{"intitule": "...", "resume": "...", "contexte": "...",
 "cadrage": {"titre": "...", "points": ["...", "...", "..."]},
 "milestones": [{"titre": "...", "phases": [{"titre": "...",
   "items": [{"tache": 1, "titre": "...", "points": ["...", "...", "..."]}]}]}],
 "restitution": {"titre": "...", "points": ["...", "...", "..."]},
 "livrables": "...", "remarques": ["..."]}"""


# ------------------------------------------------------------------ modèle


@dataclass
class QuoteItem:
    title: str
    jeh: int
    points: list[str]
    kind: str = "task"  # task, framing (cadrage) ou closing (rapport final et restitution)
    code: str = ""
    sp: int = 0
    first_week: int = 0
    last_week: int = 0

    @property
    def weeks_label(self) -> str:
        return _weeks_label(self.first_week, self.last_week)

    @property
    def heading(self) -> str:
        return f"Item {self.code} (SP{self.sp}) : {self.title} ({self.weeks_label}, {self.jeh} JEH)"


@dataclass
class QuotePhase:
    title: str
    items: list[QuoteItem]
    number: int = 0

    @property
    def jeh(self) -> int:
        return sum(i.jeh for i in self.items)

    @property
    def weeks(self) -> list[int]:
        return sorted({w for i in self.items for w in range(i.first_week, i.last_week + 1)})


@dataclass
class Milestone:
    title: str
    phases: list[QuotePhase]

    @property
    def jeh(self) -> int:
        return sum(p.jeh for p in self.phases)

    @property
    def weeks(self) -> list[int]:
        return sorted({w for p in self.phases for w in p.weeks})


@dataclass
class Quote:
    title: str
    summary: str
    context: str
    milestones: list[Milestone]
    deliverables: str
    remarks: list[str]
    consultants: int
    valid_until: str
    public: bool
    warnings: list[str] = field(default_factory=list)

    @property
    def phases(self) -> list[QuotePhase]:
        return [p for m in self.milestones for p in m.phases]

    @property
    def items(self) -> list[QuoteItem]:
        return [i for p in self.phases for i in p.items]

    @property
    def jeh(self) -> int:
        return sum(m.jeh for m in self.milestones)

    @property
    def weeks(self) -> int:
        """Durée totale : kick-off, réalisation, closing."""
        return max((i.last_week for i in self.items), default=1) + 1

    @property
    def amounts(self) -> dict[str, int]:
        return amounts(self.jeh)

    def recap(self) -> list[dict[str, Any]]:
        """Tableau récapitulatif : une ligne par milestone, puis le total."""
        rows = [{"label": _milestone_label(i, m, len(self.milestones)), "jeh": m.jeh, **amounts(m.jeh)}
                for i, m in enumerate(self.milestones, start=1)]
        return [*rows, {"label": "Total bon de commande", "jeh": self.jeh, **self.amounts}]

    def calendar(self) -> list[dict[str, Any]]:
        """Lignes du calendrier prévisionnel : semaines occupées par le kick-off, chaque phase, le closing."""
        rows: list[dict[str, Any]] = [{"label": "Kick-off", "kind": "milestone", "weeks": [1]}]
        for i, milestone in enumerate(self.milestones, start=1):
            if len(self.milestones) > 1:
                rows.append({"label": _milestone_label(i, milestone, len(self.milestones)), "kind": "milestone",
                             "weeks": milestone.weeks})
            rows += [{"label": f"Phase {p.number} · {p.title} ({p.jeh} JEH)", "kind": "phase", "weeks": p.weeks}
                     for p in milestone.phases]
        rows.append({"label": "Closing", "kind": "milestone", "weeks": [self.weeks]})
        return rows

    def deadline_text(self) -> str:
        work = self.weeks - 2
        detail = ""
        if len(self.milestones) > 1:
            parts = [f"{len(m.weeks)} semaines pour le milestone {i} ({m.title})"
                     for i, m in enumerate(self.milestones, start=1)]
            detail = " : " + ", ".join(parts)
        start = (
            "Les travaux démarrent à la notification du marché."
            if self.public
            else "La convention et le bon de commande sont signés, et l'acompte réglé, avant le début des travaux."
        )
        return (
            f"L'étude est estimée à {self.weeks} semaines à compter de la date de lancement : une semaine de "
            f"kick-off, {work} semaine{'s' if work > 1 else ''} de réalisation{detail}, et une semaine de closing "
            f"réservée à la confirmation des livrables finaux (procès-verbal final). {start}"
        )

    def schedule_text(self) -> str:
        parts = ["Semaine 1 : kick-off."]
        for i, milestone in enumerate(self.milestones, start=1):
            label = _milestone_label(i, milestone, len(self.milestones)) if len(self.milestones) > 1 else "réalisation"
            parts.append(f"{_weeks_label(milestone.weeks[0], milestone.weeks[-1]).capitalize()} : {label}.")
        parts.append(f"Semaine {self.weeks} : closing.")
        return " ".join(parts) + " Les semaines sont comptées à partir du lancement de l'étude."

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for milestone, raw_m in zip(self.milestones, data["milestones"], strict=True):
            raw_m.update(jeh=milestone.jeh, weeks=milestone.weeks)
            for phase, raw_p in zip(milestone.phases, raw_m["phases"], strict=True):
                raw_p.update(jeh=phase.jeh, weeks=phase.weeks)
                for item, raw_i in zip(phase.items, raw_p["items"], strict=True):
                    raw_i.update(weeks_label=item.weeks_label, heading=item.heading)
        data.update(
            jeh=self.jeh,
            weeks=self.weeks,
            jeh_price_ht=n7.JEH_PRICE_HT,
            deadline_text=self.deadline_text(),
            schedule_text=self.schedule_text(),
            recap=self.recap(),
            calendar=self.calendar(),
            **self.amounts,
        )
        return data


def amounts(jeh: int) -> dict[str, int]:
    """Prestation, frais de structure, total HT, TVA et TTC d'un nombre de JEH."""
    prestation = n7.price_ht(jeh)
    fee = n7.structure_fee_ht(prestation)
    total = prestation + fee
    vat = round(total * n7.VAT_RATE)
    return {"prestation_ht": prestation, "structure_fee_ht": fee, "total_ht": total, "vat": vat,
            "total_ttc": total + vat}


def _weeks_label(first: int, last: int) -> str:
    return f"semaine {first}" if first == last else f"semaines {first} à {last}"


def _milestone_label(index: int, milestone: Milestone, count: int) -> str:
    return f"Milestone {index} : {milestone.title}" if count > 1 else milestone.title


# ------------------------------------------------------------------ assemblage


def _text(value: Any, limit: int = 600) -> str:
    return " ".join(str(value or "").split())[:limit]


def _points(value: Any) -> list[str]:
    points = []
    for raw in value if isinstance(value, list) else []:
        point = _text(raw, MAX_POINT_CHARS).lstrip("-•*· ").strip()
        if point:
            points.append(point)
    return points[:MAX_POINTS]


def _framing(data: Mapping[str, Any], key: str, default: str, kind: str, jeh: int) -> QuoteItem:
    block = data.get(key) if isinstance(data.get(key), dict) else {}
    return QuoteItem(title=_text(block.get("titre"), 120) or default, jeh=jeh, points=_points(block.get("points")),
                     kind=kind)


def assemble(data: Mapping[str, Any], pricing: Pricing) -> tuple[list[Milestone], list[str]]:
    """Phases et items proposés par le modèle, recalés sur les tâches chiffrées ; cadrage en
    tête, rapport final et restitution en fin, toute tâche oubliée ajoutée."""
    packages = pricing.packages
    warnings: list[str] = []
    used: set[int] = set()
    milestones: list[Milestone] = []
    for raw_m in data.get("milestones") or []:
        if not isinstance(raw_m, dict):
            continue
        phases = []
        for raw_p in raw_m.get("phases") or []:
            if not isinstance(raw_p, dict):
                continue
            items = []
            for raw_i in raw_p.get("items") or []:
                number = raw_i.get("tache") if isinstance(raw_i, dict) else None
                if not isinstance(number, int) or not 1 <= number <= len(packages) or number in used:
                    continue  # le modèle ne crée pas de JEH : seules les tâches chiffrées deviennent des items
                used.add(number)
                package = packages[number - 1]
                items.append(QuoteItem(title=_text(raw_i.get("titre"), 120) or package.title, jeh=package.jeh,
                                       points=_points(raw_i.get("points"))))
            if items:
                phases.append(QuotePhase(title=_text(raw_p.get("titre"), 120) or "Réalisation", items=items))
        if phases:
            milestones.append(Milestone(title=_text(raw_m.get("titre"), 120) or "Réalisation de l'étude",
                                        phases=phases))

    missing = [p for n, p in enumerate(packages, start=1) if n not in used]
    if missing:
        if data:
            warnings.append(f"Tâches reprises sans description : {', '.join(p.title for p in missing)}.")
        if not milestones:
            milestones = [Milestone(title="Réalisation de l'étude", phases=[QuotePhase(title="Réalisation", items=[])])]
        milestones[-1].phases[-1].items += [QuoteItem(title=p.title, jeh=p.jeh, points=[]) for p in missing]

    milestones[0].phases.insert(
        0, QuotePhase(title="Cadrage", items=[_framing(data, "cadrage", FRAMING_DEFAULT, "framing", n7.FRAMING_JEH)])
    )
    milestones[-1].phases.append(
        QuotePhase(title=CLOSING_DEFAULT,
                   items=[_framing(data, "restitution", CLOSING_DEFAULT, "closing", n7.CLOSING_JEH)])
    )
    sp = 0
    for number, phase in enumerate((p for m in milestones for p in m.phases), start=1):
        phase.number = number
        for index, item in enumerate(phase.items, start=1):
            sp += 1
            item.code, item.sp = f"{number}.{index}", sp
    return milestones, warnings


def schedule(items: Sequence[QuoteItem], consultants: int) -> None:
    """Semaines de chaque item : 1 JEH par intervenant et par semaine, à partir de la semaine 2
    (la semaine 1 est le kick-off) ; cadrage et restitution occupent une semaine à eux seuls."""
    capacity = max(1, consultants) * n7.JEH_PER_CONSULTANT_WEEK
    week, used = 2, 0
    for item in items:
        alone = item.kind != "task"
        if alone and used:
            week, used = week + 1, 0
        first = None
        for _ in range(max(1, item.jeh)):
            if used >= capacity:
                week, used = week + 1, 0
            first = first or week
            used += 1
        item.first_week, item.last_week = first or week, week
        if alone:
            week, used = week + 1, 0


# ------------------------------------------------------------------ génération


def _fact(facts: Mapping[str, Fact], key: str) -> str:
    fact = facts.get(key)
    return fact.display if fact and fact.found else ""


def build_messages(facts: Mapping[str, Fact], pricing: Pricing, sources: Sequence[Source]) -> list[dict[str, str]]:
    tasks = "\n".join(f"T{n}. {p.title} ({p.filiere}, {p.jeh} JEH)" for n, p in enumerate(pricing.packages, start=1))
    context = "\n".join(
        f"{label} : {value}"
        for label, value in (("Objet", _fact(facts, "objet")), ("Acheteur", _fact(facts, "acheteur")),
                             ("Tranches ou lots", _fact(facts, "lots")))
        if value
    )
    blocks = "\n\n".join(f"[{s.n}] ({s.type_label} — {s.location})\n{s.text}" for s in sources)
    user = f"{context}\n\nTâches chiffrées :\n{tasks}\n\nExtraits du dossier :\n\n{blocks or 'Aucun extrait.'}"
    return [{"role": "system", "content": QUOTE_PROMPT}, {"role": "user", "content": user}]


def _remarks(data: Mapping[str, Any], public: bool) -> list[str]:
    remarks = [_text(r, 400) for r in (data.get("remarques") or []) if _text(r)][:3]
    remarks.append(
        f"Des frais de structure de {round(n7.STRUCTURE_FEE_RATE * 100)} % de la prestation HT s'appliquent ; "
        "ils sont obligatoires."
    )
    if public:
        remarks.append("Ce chiffrage sert de base au bordereau de prix et au mémoire technique de l'offre.")
    else:
        remarks.append(
            "Ce devis n'a aucune valeur contractuelle. L'acceptation de celui-ci sera effectuée par "
            "l'intermédiaire de la Convention dédiée."
        )
    return remarks


def build_quote(
    *,
    pricing: Pricing,
    facts: Mapping[str, Fact],
    manifest: Mapping[str, Any],
    retrieve: Retriever,
    llm: LLM,
    today: date,
) -> Quote | None:
    """Proposition de chiffrage du dossier ; `None` si aucune tâche n'a pu être chiffrée."""
    if not pricing.packages:
        return None
    sources = to_sources(gather_sources(retrieve, QUOTE_QUERIES))
    warnings: list[str] = []
    try:
        data = parse_json_object(llm(build_messages(facts, pricing, sources)))
    except Exception as exc:  # noqa: BLE001 - un devis sans rédaction vaut mieux que pas de devis
        logger.warning(f"Méthodologie non rédigée : {exc}")
        data = {}
    if not data:
        warnings.append("Méthodologie non rédigée par le modèle : seuls les intitulés des tâches sont repris.")

    milestones, assembly_warnings = assemble(data, pricing)
    warnings += assembly_warnings
    consultants = pricing.consultants or sum(pricing.team.values()) or 1
    public = any(d.get("doc_type") in PUBLIC_DOC_TYPES for d in manifest.get("documents", []))
    quote = Quote(
        title=_text(data.get("intitule"), 160) or _fact(facts, "objet") or "Étude",
        summary=_text(data.get("resume"), 300) or ", ".join(p.title for m in milestones for p in m.phases),
        context=_text(data.get("contexte"), 2000)
        or ". ".join(x for x in (_fact(facts, "acheteur"), _fact(facts, "objet")) if x),
        milestones=milestones,
        deliverables=_text(data.get("livrables"), 600) or "Rapport final, support de restitution et fichiers sources.",
        remarks=_remarks(data, public),
        consultants=consultants,
        valid_until=(today + timedelta(days=VALIDITY_DAYS)).strftime("%d/%m/%Y"),
        public=public,
        warnings=warnings,
    )
    schedule(quote.items, consultants)

    if pricing.weeks and quote.weeks > pricing.weeks:
        quote.warnings.append(
            f"Le planning ({quote.weeks} semaines, kick-off et closing compris) dépasse le délai demandé "
            f"({pricing.weeks:g} semaines) : renforcer l'équipe ou resserrer le kick-off et le closing."
        )
    written = " ".join([quote.context, *(pt for item in quote.items for pt in item.points)])
    figures = unverified_figures(written, sources)
    if figures:
        quote.warnings.append(f"Chiffres de la méthodologie absents des extraits, à vérifier : {', '.join(figures)}.")
    return quote
