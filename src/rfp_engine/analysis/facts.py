"""Fiche d'un dossier : informations clés extraites par le LLM, chacune citée.

Les champs sont regroupés par thème ; pour chaque thème, les extraits pertinents sont
recherchés puis le LLM remplit un objet JSON dont chaque valeur porte ses sources. Rien
n'est inventé par défaut : un champ absent reste vide, une source hors liste est retirée,
un chiffre introuvable dans les extraits cités est signalé.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from loguru import logger

from rfp_engine.synthesis.answering import LLM, Source, to_sources, unverified_figures

Kind = Literal["text", "list", "number", "date"]
Retriever = Callable[[str], list[dict[str, Any]]]
# Versions chiffrées de champs déjà affichés en clair : utiles au calcul, pas à la lecture.
INTERNAL_KEYS = frozenset({"date_limite_iso", "poids_prix", "delai_semaines", "budget_ht"})
MAX_SOURCES = 8  # au-delà, le prompt d'un modèle local devient lent sans gain net
# ~3 000 tokens d'extraits : tient dans le quota par minute des offres gratuites (Groq : 8 000).
MAX_PROMPT_CHARS = 10_000


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    instruction: str
    kind: Kind = "text"


@dataclass(frozen=True)
class FactGroup:
    key: str
    title: str
    queries: tuple[str, ...]
    fields: tuple[FieldSpec, ...]


@dataclass(frozen=True)
class SourceRef:
    chunk_id: str
    location: str
    doc_type: str


@dataclass
class Fact:
    key: str
    label: str
    group: str
    value: str | list[str] | float | None
    sources: list[SourceRef] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return self.value not in (None, "", [])

    @property
    def display(self) -> str:
        if not self.found:
            return "Non trouvé dans le dossier"
        if isinstance(self.value, list):
            return " ; ".join(self.value)
        if isinstance(self.value, float):
            return f"{self.value:g}"
        return str(self.value)


GROUPS: tuple[FactGroup, ...] = (
    FactGroup(
        "identite",
        "Identité du marché",
        ("objet du marché acheteur pouvoir adjudicateur", "procédure de passation lots durée du marché"),
        (
            FieldSpec("acheteur", "Acheteur", "Nom de l'acheteur (pouvoir adjudicateur)"),
            FieldSpec("objet", "Objet", "Objet du marché, en une phrase"),
            FieldSpec("procedure", "Procédure", "Procédure de passation (MAPA, appel d'offres ouvert…)"),
            FieldSpec("lots", "Lots", "Intitulé de chaque lot ; liste vide s'il n'y a qu'un lot", "list"),
            FieldSpec("duree_marche", "Durée du marché", "Durée du marché"),
        ),
    ),
    FactGroup(
        "calendrier",
        "Dates clés",
        (
            "date et heure limites de réception des offres",
            "date limite pour poser des questions renseignements complémentaires",
            "visite des lieux délai de validité des offres",
        ),
        (
            FieldSpec("date_limite", "Date limite de remise", "Date et heure limites de réception des offres, telles qu'écrites"),
            FieldSpec("date_limite_iso", "Date limite (format ISO)", "La même date au format AAAA-MM-JJ", "date"),
            FieldSpec("date_limite_questions", "Date limite des questions", "Date limite pour poser des questions à l'acheteur"),
            FieldSpec("visite", "Visite", "Visite prévue, obligatoire ou non, et sa date"),
            FieldSpec("validite_offres", "Validité des offres", "Délai de validité des offres"),
        ),
    ),
    FactGroup(
        "criteres",
        "Critères de jugement",
        (
            "critères de jugement des offres et pondération",
            "valeur technique prix sous-critères notation",
            "variantes options négociation",
        ),
        (
            FieldSpec(
                "criteres",
                "Critères et pondérations",
                "Chaque critère avec sa pondération, par exemple « Valeur technique : 60 % » ; préciser le lot si les pondérations diffèrent",
                "list",
            ),
            FieldSpec("poids_prix", "Poids du prix (%)", "Pondération du critère prix en pourcentage (nombre seul)", "number"),
            FieldSpec("negociation", "Négociation", "L'acheteur se réserve-t-il la possibilité de négocier ?"),
            FieldSpec("variantes", "Variantes", "Variantes autorisées ou interdites"),
        ),
    ),
    FactGroup(
        "execution",
        "Exécution",
        ("délai d'exécution durée des prestations tranches phases", "livrables attendus réunions lieu d'exécution"),
        (
            FieldSpec("delai_execution", "Délai d'exécution", "Délai ou durée d'exécution des prestations"),
            FieldSpec("delai_semaines", "Délai (semaines)", "Durée d'exécution de la mission principale, en semaines (nombre seul)", "number"),
            FieldSpec("tranches", "Tranches ou phases", "Tranche ferme, tranches optionnelles ou phases, avec leur contenu", "list"),
            FieldSpec("livrables", "Livrables", "Principaux livrables attendus", "list"),
            FieldSpec("reunions", "Réunions et présence", "Réunions, déplacements ou présence demandés"),
        ),
    ),
    FactGroup(
        "financier",
        "Prix et paiement",
        ("forme du prix forfait bordereau montant estimé budget", "avance délai de paiement pénalités de retard"),
        (
            FieldSpec("forme_prix", "Forme du prix", "Prix forfaitaire, unitaire (bordereau) ou mixte"),
            FieldSpec("budget", "Budget ou estimation", "Montant estimé ou maximum, s'il est indiqué"),
            FieldSpec("budget_ht", "Budget HT (€)", "Montant estimé ou maximum en euros HT (nombre seul)", "number"),
            FieldSpec("penalites", "Pénalités de retard", "Montant des pénalités de retard et leur plafond"),
            FieldSpec("paiement", "Paiement et avance", "Délai de paiement et avance"),
        ),
    ),
    FactGroup(
        "pieces",
        "Pièces à fournir",
        ("pièces à fournir candidature offre contenu du dossier de réponse", "mémoire technique acte d'engagement CV références"),
        (
            FieldSpec("pieces_candidature", "Pièces de candidature", "Pièces de candidature exigées", "list"),
            FieldSpec("pieces_offre", "Pièces de l'offre", "Pièces de l'offre exigées", "list"),
            FieldSpec("groupement", "Groupement et sous-traitance", "Conditions de groupement ou de sous-traitance"),
            FieldSpec("depot", "Modalités de dépôt", "Plateforme de dépôt, format, signature"),
        ),
    ),
)

SYSTEM_PROMPT = """Tu extrais des informations d'un dossier d'appel d'offres pour N7 Consulting.
Réponds uniquement par un objet JSON. Pour chaque champ demandé, donne
{"valeur": ..., "sources": [numéros des extraits utilisés]}.
- valeur = null si l'information n'est pas dans les extraits. N'invente rien.
- Recopie chiffres, montants, dates et pourcentages exactement comme dans les extraits.
- Sois bref : une valeur fait au plus 25 mots, une liste au plus 8 éléments courts.
- Si des extraits se contredisent, la pièce de plus haute priorité l'emporte (questions/réponses et
  modifications du DCE, puis règlement de la consultation, puis cahiers des clauses) ; à priorité
  égale, la plus récente."""


def gather_sources(retrieve: Retriever, queries: Sequence[str]) -> list[dict[str, Any]]:
    """Extraits des requêtes d'un thème, sans doublon, en alternant les requêtes pour que
    chacune soit représentée, plafonnés en nombre et en taille totale."""
    rankings = [retrieve(query) for query in queries]
    hits: list[dict[str, Any]] = []
    seen: set[str] = set()
    budget = MAX_PROMPT_CHARS
    for rank in range(max((len(r) for r in rankings), default=0)):
        for ranking in rankings:
            if rank >= len(ranking) or ranking[rank]["id"] in seen or len(hits) >= MAX_SOURCES:
                continue
            hit = ranking[rank]
            if len(hit["text"]) > budget:
                continue
            seen.add(hit["id"])
            hits.append(hit)
            budget -= len(hit["text"])
    return hits


def _kind_hint(kind: Kind) -> str:
    return {"text": "texte", "list": "liste de textes", "number": "nombre", "date": "AAAA-MM-JJ"}[kind]


def build_messages(group: FactGroup, sources: Sequence[Source]) -> list[dict[str, str]]:
    blocks = []
    for s in sources:
        date_note = f" — daté du {s.doc_date}" if s.doc_date else ""
        blocks.append(f"[{s.n}] ({s.type_label} — {s.location}{date_note} — priorité {s.precedence})\n{s.text}")
    fields = "\n".join(f'- "{f.key}" ({_kind_hint(f.kind)}) : {f.instruction}' for f in group.fields)
    example = ", ".join(f'"{f.key}": {{"valeur": ..., "sources": [1]}}' for f in group.fields[:2])
    user = (
        "Extraits du dossier :\n\n" + "\n\n".join(blocks)
        + f"\n\nThème : {group.title}\nChamps à remplir :\n{fields}\n\nFormat attendu : {{{example}, ...}}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def parse_json_object(text: str) -> dict[str, Any]:
    """Objet JSON d'une réponse de LLM, même entouré de texte ou d'un bloc de code."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return {}
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return {}
    return data if isinstance(data, dict) else {}


_NUMBER = re.compile(r"-?\d[\d\s  ]*(?:[.,]\d+)?")


def coerce(value: Any, kind: Kind) -> str | list[str] | float | None:
    if value in (None, "", [], {}) or (isinstance(value, str) and value.strip().lower() in {"null", "none", "n/a"}):
        return None
    if kind == "list":
        items = value if isinstance(value, list) else [value]
        cleaned = [str(v).strip() for v in items if str(v).strip()]
        return cleaned or None
    if kind == "number":
        if isinstance(value, int | float):
            return float(value)
        match = _NUMBER.search(str(value))
        if not match:
            return None
        return float(re.sub(r"[\s  ]", "", match.group()).replace(",", "."))
    if kind == "date":
        text = str(value).strip()
        try:
            return date.fromisoformat(text[:10]).isoformat()
        except ValueError:
            return None
    return str(value).strip()


def parse_group(group: FactGroup, data: dict[str, Any], sources: Sequence[Source]) -> list[Fact]:
    by_number = {s.n: s for s in sources}
    facts = []
    for spec in group.fields:
        raw = data.get(spec.key)
        if isinstance(raw, dict):
            value, numbers = raw.get("valeur", raw.get("value")), raw.get("sources", [])
        else:
            value, numbers = raw, []
        value = coerce(value, spec.kind)
        cited = [by_number[n] for n in numbers if isinstance(n, int) and n in by_number] if value is not None else []
        refs = [SourceRef(s.chunk_id, s.location, s.doc_type) for s in cited]
        unverified: list[str] = []
        if value is not None and spec.kind != "date":
            shown = value if isinstance(value, str) else " ".join(value) if isinstance(value, list) else f"{value:g}"
            unverified = unverified_figures(shown, cited or list(sources))
        facts.append(Fact(spec.key, spec.label, group.key, value, refs, unverified))
    return facts


def extract_group(
    group: FactGroup, retrieve: Retriever, llm: LLM, errors: list[str] | None = None
) -> list[Fact]:
    """Champs d'un thème ; un échec du modèle est noté dans `errors` sans arrêter l'analyse."""
    hits = gather_sources(retrieve, group.queries)
    if not hits:
        return [Fact(f.key, f.label, group.key, None) for f in group.fields]
    sources = to_sources(hits)
    try:
        reply = llm(build_messages(group, sources))
        data = parse_json_object(reply)
        if not data and errors is not None:
            errors.append(f"{group.title} : réponse du modèle illisible ({reply[:80]!r})")
    except Exception as exc:  # noqa: BLE001 - un thème raté ne doit pas faire échouer l'analyse
        logger.warning(f"Extraction « {group.title} » impossible : {exc}")
        if errors is not None:
            errors.append(f"{group.title} : {str(exc)[:160]}")
        data = {}
    return parse_group(group, data, sources)


def facts_by_key(facts: Sequence[Fact]) -> dict[str, Fact]:
    return {f.key: f for f in facts}
