"""Méthodologie proposée pour répondre au dossier, découpée comme dans les propositions N7.

Le modèle rédige ce qui demande de comprendre le dossier : phases, intitulés et trois points
concrets par item. Les chiffres restent calculés :
- un item par tâche chiffrée, avec les JEH du chiffrage ;
- un JEH de cadrage en ouverture, un JEH de rapport final et restitution en clôture ;
- semaines planifiées selon l'équipe (1 JEH par intervenant et par semaine), après une semaine
  de kick-off et avant une semaine de closing.

La méthodologie se retravaille ensuite en discutant avec l'IA (`edit_methodology`) : le modèle
applique la demande, le code renumérote, replanifie et signale les chiffres inventés.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from loguru import logger

from rfp_engine.analysis.facts import Fact, Retriever, gather_sources, parse_json_object
from rfp_engine.analysis.pricing import Pricing
from rfp_engine.domain import n7
from rfp_engine.synthesis.answering import LLM, Source, to_sources, unverified_figures

METHODOLOGY_QUERIES = (
    "contexte et objectif de l'étude, besoin de l'acheteur",
    "prestations attendues, contenu de la mission, méthodologie",
    "livrables attendus, rendus, réunions de suivi",
)
MAX_POINTS = 3
MAX_POINT_CHARS = 320
MAX_ITEM_JEH = 10
MAX_VERSIONS = 10  # versions précédentes gardées pour « annuler »
KINDS = {"cadrage": "framing", "restitution": "closing", "tache": "task"}
FRAMING_DEFAULT = "Cadrage et analyse de l'existant"
CLOSING_DEFAULT = "Rapport final et restitution"

METHODOLOGY_PROMPT = """Tu rédiges la méthodologie qu'N7 Consulting, Junior-Entreprise de l'ENSEEIHT,
propose pour répondre à un dossier : des phases découpées en items ; chaque item a un intitulé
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
5. "contexte" : 3 à 5 phrases sur l'acheteur, son besoin et l'objectif de l'étude.
   "resume" : les grands blocs de la mission en une ligne, séparés par des virgules.
   "livrables" : une phrase qui liste ce qui est remis.
   "hypotheses" : au plus 3 hypothèses ou points de périmètre à faire valider par l'acheteur.
Réponds uniquement par un objet JSON :
{"intitule": "...", "resume": "...", "contexte": "...",
 "cadrage": {"titre": "...", "points": ["...", "...", "..."]},
 "milestones": [{"titre": "...", "phases": [{"titre": "...",
   "items": [{"tache": 1, "titre": "...", "points": ["...", "...", "..."]}]}]}],
 "restitution": {"titre": "...", "points": ["...", "...", "..."]},
 "livrables": "...", "hypotheses": ["..."]}"""


EDIT_PROMPT = """Tu retravailles avec le pôle commercial de N7 Consulting la méthodologie proposée pour
un appel d'offres. On te donne la méthodologie actuelle (JSON), des extraits du dossier et une
demande. Applique la demande, et elle seule : garde tel quel tout le reste.
Règles :
1. Chaque item a un intitulé court, au plus trois points concrets, une charge "jeh" (nombre entier ;
   1 JEH ≈ 15 h de travail d'un intervenant sur une semaine) et un "type" : "cadrage", "tache" ou
   "restitution".
2. Ne change les JEH que si la demande le dit, ou si tu ajoutes ou retires du travail.
3. Tu peux ajouter, retirer, fusionner, déplacer ou renommer phases et items, et modifier
   l'intitulé, le résumé, le contexte, les livrables et les hypothèses.
4. N'écris aucun chiffre, montant ni date absent des extraits, de la méthodologie et de la demande.
5. "message" : deux phrases au plus qui disent ce que tu as changé, ou pourquoi tu ne l'as pas fait.
Réponds uniquement par un objet JSON de même forme que la méthodologie actuelle, avec en plus
la clé "message"."""


# ------------------------------------------------------------------ modèle


@dataclass
class MethodItem:
    title: str
    jeh: int
    points: list[str]
    kind: str = "task"  # task, framing (cadrage) ou closing (rapport final et restitution)
    code: str = ""
    first_week: int = 0
    last_week: int = 0

    @property
    def weeks_label(self) -> str:
        if self.first_week == self.last_week:
            return f"semaine {self.first_week}"
        return f"semaines {self.first_week} à {self.last_week}"


@dataclass
class Phase:
    title: str
    items: list[MethodItem]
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
    phases: list[Phase]

    @property
    def jeh(self) -> int:
        return sum(p.jeh for p in self.phases)


@dataclass
class Methodology:
    title: str
    summary: str
    context: str
    milestones: list[Milestone]
    deliverables: str
    assumptions: list[str]
    consultants: int
    warnings: list[str] = field(default_factory=list)

    @property
    def phases(self) -> list[Phase]:
        return [p for m in self.milestones for p in m.phases]

    @property
    def items(self) -> list[MethodItem]:
        return [i for p in self.phases for i in p.items]

    @property
    def jeh(self) -> int:
        return sum(m.jeh for m in self.milestones)

    @property
    def weeks(self) -> int:
        """Durée totale : kick-off (semaine 1), réalisation, closing (dernière semaine)."""
        return max((i.last_week for i in self.items), default=1) + 1

    def finalize(self) -> Methodology:
        """Numérote phases et items, puis planifie les semaines."""
        for number, phase in enumerate(self.phases, start=1):
            phase.number = number
            for index, item in enumerate(phase.items, start=1):
                item.code = f"{number}.{index}"
        schedule(self.items, self.consultants)
        return self

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for milestone, raw_m in zip(self.milestones, data["milestones"], strict=True):
            raw_m["jeh"] = milestone.jeh
            for phase, raw_p in zip(milestone.phases, raw_m["phases"], strict=True):
                raw_p.update(jeh=phase.jeh, weeks=phase.weeks)
                for item, raw_i in zip(phase.items, raw_p["items"], strict=True):
                    raw_i["weeks_label"] = item.weeks_label
        data.update(jeh=self.jeh, weeks=self.weeks)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Methodology:
        milestones = [
            Milestone(
                title=m["title"],
                phases=[Phase(title=p["title"],
                              items=[MethodItem(title=i["title"], jeh=i["jeh"], points=list(i["points"]),
                                                kind=i.get("kind", "task")) for i in p["items"]])
                        for p in m["phases"]],
            )
            for m in data["milestones"]
        ]
        return cls(title=data["title"], summary=data.get("summary", ""), context=data.get("context", ""),
                   milestones=milestones, deliverables=data.get("deliverables", ""),
                   assumptions=list(data.get("assumptions", [])), consultants=int(data.get("consultants") or 1))


def schedule(items: Sequence[MethodItem], consultants: int) -> None:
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


def _framing(data: Mapping[str, Any], key: str, default: str, kind: str, jeh: int) -> MethodItem:
    block = data.get(key) if isinstance(data.get(key), dict) else {}
    return MethodItem(title=_text(block.get("titre"), 120) or default, jeh=jeh, points=_points(block.get("points")),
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
                items.append(MethodItem(title=_text(raw_i.get("titre"), 120) or package.title, jeh=package.jeh,
                                        points=_points(raw_i.get("points"))))
            if items:
                phases.append(Phase(title=_text(raw_p.get("titre"), 120) or "Réalisation", items=items))
        if phases:
            milestones.append(Milestone(title=_text(raw_m.get("titre"), 120) or "Réalisation de l'étude",
                                        phases=phases))

    missing = [p for n, p in enumerate(packages, start=1) if n not in used]
    if missing:
        if data:
            warnings.append(f"Tâches reprises sans description : {', '.join(p.title for p in missing)}.")
        if not milestones:
            milestones = [Milestone(title="Réalisation de l'étude", phases=[Phase(title="Réalisation", items=[])])]
        milestones[-1].phases[-1].items += [MethodItem(title=p.title, jeh=p.jeh, points=[]) for p in missing]

    milestones[0].phases.insert(
        0, Phase(title="Cadrage", items=[_framing(data, "cadrage", FRAMING_DEFAULT, "framing", n7.FRAMING_JEH)])
    )
    milestones[-1].phases.append(
        Phase(title=CLOSING_DEFAULT, items=[_framing(data, "restitution", CLOSING_DEFAULT, "closing", n7.CLOSING_JEH)])
    )
    return milestones, warnings


# ------------------------------------------------------------------ génération


def _fact(facts: Mapping[str, Fact], key: str) -> str:
    fact = facts.get(key)
    return fact.display if fact and fact.found else ""


def _blocks(sources: Sequence[Source]) -> str:
    return "\n\n".join(f"[{s.n}] ({s.type_label} — {s.location})\n{s.text}" for s in sources) or "Aucun extrait."


def build_messages(facts: Mapping[str, Fact], pricing: Pricing, sources: Sequence[Source]) -> list[dict[str, str]]:
    tasks = "\n".join(f"T{n}. {p.title} ({p.filiere}, {p.jeh} JEH)" for n, p in enumerate(pricing.packages, start=1))
    context = "\n".join(
        f"{label} : {value}"
        for label, value in (("Objet", _fact(facts, "objet")), ("Acheteur", _fact(facts, "acheteur")),
                             ("Tranches ou lots", _fact(facts, "lots")))
        if value
    )
    user = f"{context}\n\nTâches chiffrées :\n{tasks}\n\nExtraits du dossier :\n\n{_blocks(sources)}"
    return [{"role": "system", "content": METHODOLOGY_PROMPT}, {"role": "user", "content": user}]


def _check_figures(methodology: Methodology, sources: Sequence[Source], *, allowed: str = "") -> None:
    written = " ".join([methodology.context, *(pt for item in methodology.items for pt in item.points)])
    extra = Source(n=0, chunk_id="", source_file="", doc_type="", type_label="", page_start=None, page_end=None,
                   section="", doc_date=None, precedence=0, score=0.0, text=allowed)
    known = [*sources, extra] if allowed else sources
    figures = unverified_figures(written, known)
    if figures:
        methodology.warnings.append(f"Chiffres absents des extraits, à vérifier : {', '.join(figures)}.")


def build_methodology(
    *,
    pricing: Pricing,
    facts: Mapping[str, Fact],
    retrieve: Retriever,
    llm: LLM,
) -> Methodology | None:
    """Méthodologie proposée pour le dossier ; `None` si aucune tâche n'a pu être chiffrée."""
    if not pricing.packages:
        return None
    sources = to_sources(gather_sources(retrieve, METHODOLOGY_QUERIES))
    warnings: list[str] = []
    try:
        data = parse_json_object(llm(build_messages(facts, pricing, sources)))
    except Exception as exc:  # noqa: BLE001 - une méthodologie sans rédaction vaut mieux que rien
        logger.warning(f"Méthodologie non rédigée : {exc}")
        data = {}
    if not data:
        warnings.append("Méthodologie non rédigée par le modèle : seuls les intitulés des tâches sont repris.")

    milestones, assembly_warnings = assemble(data, pricing)
    methodology = Methodology(
        title=_text(data.get("intitule"), 160) or _fact(facts, "objet") or "Étude",
        summary=_text(data.get("resume"), 300) or ", ".join(p.title for m in milestones for p in m.phases),
        context=_text(data.get("contexte"), 2000)
        or ". ".join(x for x in (_fact(facts, "acheteur"), _fact(facts, "objet")) if x),
        milestones=milestones,
        deliverables=_text(data.get("livrables"), 600) or "Rapport final, support de restitution et fichiers sources.",
        assumptions=[_text(h, 400) for h in (data.get("hypotheses") or []) if _text(h)][:3],
        consultants=pricing.consultants or sum(pricing.team.values()) or 1,
        warnings=warnings + assembly_warnings,
    ).finalize()
    if pricing.weeks and methodology.weeks > pricing.weeks:
        methodology.warnings.append(
            f"Le planning ({methodology.weeks} semaines, kick-off et closing compris) dépasse le délai demandé "
            f"({pricing.weeks:g} semaines) : renforcer l'équipe ou resserrer le kick-off et le closing."
        )
    _check_figures(methodology, sources)
    return methodology


# ------------------------------------------------------------------ retouches par la discussion


def to_plan(method: Mapping[str, Any]) -> dict[str, Any]:
    """Méthodologie sous la forme montrée au modèle : en français, sans les champs calculés."""
    labels = {v: k for k, v in KINDS.items()}
    return {
        "intitule": method["title"],
        "resume": method.get("summary", ""),
        "contexte": method.get("context", ""),
        "milestones": [
            {"titre": m["title"], "phases": [
                {"titre": p["title"], "items": [
                    {"titre": i["title"], "type": labels.get(i.get("kind", "task"), "tache"), "jeh": i["jeh"],
                     "points": i["points"]}
                    for i in p["items"]]}
                for p in m["phases"]]}
            for m in method["milestones"]
        ],
        "livrables": method.get("deliverables", ""),
        "hypotheses": method.get("assumptions", []),
    }


def _jeh(value: Any) -> int:
    try:
        jeh = round(float(str(value).replace(",", ".")))
    except ValueError:
        return 1
    return min(MAX_ITEM_JEH, max(1, jeh))


def from_plan(plan: Mapping[str, Any], base: Methodology) -> Methodology:
    """Méthodologie renvoyée par le modèle, lue avec tolérance ; ce qui manque est repris de `base`."""
    milestones = []
    for raw_m in plan.get("milestones") or []:
        if not isinstance(raw_m, dict):
            continue
        phases = []
        for raw_p in raw_m.get("phases") or []:
            if not isinstance(raw_p, dict):
                continue
            items = [
                MethodItem(title=_text(raw_i.get("titre"), 120), jeh=_jeh(raw_i.get("jeh")),
                           points=_points(raw_i.get("points")), kind=KINDS.get(str(raw_i.get("type")), "task"))
                for raw_i in raw_p.get("items") or []
                if isinstance(raw_i, dict) and _text(raw_i.get("titre"))
            ]
            if items:
                phases.append(Phase(title=_text(raw_p.get("titre"), 120) or "Réalisation", items=items))
        if phases:
            milestones.append(Milestone(title=_text(raw_m.get("titre"), 120) or "Réalisation de l'étude",
                                        phases=phases))
    if not milestones:
        raise ValueError("La méthodologie renvoyée par le modèle est vide : demande non appliquée, reformulez-la.")
    hypotheses = plan.get("hypotheses")
    return Methodology(
        title=_text(plan.get("intitule"), 160) or base.title,
        summary=_text(plan.get("resume"), 300) or base.summary,
        context=_text(plan.get("contexte"), 2000) or base.context,
        milestones=milestones,
        deliverables=_text(plan.get("livrables"), 600) or base.deliverables,
        assumptions=[_text(h, 400) for h in hypotheses if _text(h)][:5]
        if isinstance(hypotheses, list) else base.assumptions,
        consultants=base.consultants,
    ).finalize()


def edit_methodology(
    current: Mapping[str, Any], instruction: str, sources: Sequence[Source], llm: LLM
) -> tuple[Methodology, str]:
    """Applique une demande formulée en français (« ajoute une phase de tests », « passe le calage
    à 3 JEH ») ; renvoie la nouvelle méthodologie et le message du modèle."""
    base = Methodology.from_dict(current)
    plan = json.dumps(to_plan(current), ensure_ascii=False)
    messages = [
        {"role": "system", "content": EDIT_PROMPT},
        {"role": "user", "content": f"Méthodologie actuelle :\n{plan}\n\nExtraits du dossier :\n\n{_blocks(sources)}"
                                    f"\n\nDemande : {instruction}"},
    ]
    data = parse_json_object(llm(messages))
    if not data:
        raise ValueError("Réponse du modèle illisible : demande non appliquée, réessayez.")
    method = from_plan(data, base)
    _check_figures(method, sources, allowed=f"{instruction} {plan}")
    message = _text(data.get("message"), 500) or "Méthodologie mise à jour."
    return method, message
