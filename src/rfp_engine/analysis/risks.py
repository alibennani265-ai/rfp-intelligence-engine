"""Détection des clauses à risque pour une Junior-Entreprise, sans LLM.

Chaque règle est une expression régulière appliquée au texte replié (minuscules, sans
accents, même longueur que l'original : l'extrait affiché garde ses accents). Une
négation juste avant l'occurrence (« n'est pas exécutée en régie ») l'annule. Chaque
risque renvoie aux extraits exacts (pièce, page) et propose une parade.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Severity = Literal["bloquant", "majeur", "mineur"]
SEVERITY_ORDER: dict[str, int] = {"bloquant": 0, "majeur": 1, "mineur": 2}
MAX_EVIDENCE = 3
_NEGATION = re.compile(r"\b(pas|non|aucune?|ni|sans|interdite?s?|exclue?s?|proscrite?s?)\b")
_NUMBER_WORDS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "douze": 12}


def fold_same_length(text: str) -> str:
    """Minuscules sans accents, caractère pour caractère (les positions restent valables)."""
    return "".join(unicodedata.normalize("NFKD", c)[0] for c in text.replace("’", "'")).lower()


def _rx(pattern: str) -> re.Pattern[str]:
    """Une espace dans un motif accepte tout blanc, saut de ligne compris (texte de PDF)."""
    return re.compile(pattern.replace(" ", r"\s+"))


def _to_int(token: str) -> int | None:
    token = token.strip()
    if token.isdigit():
        return int(token)
    return _NUMBER_WORDS.get(token)


def _warranty_too_long(match: re.Match[str]) -> bool:
    """Garantie de plus de 3 mois : au-delà de ce qu'une JE peut assurer après l'étude."""
    amount, unit = _to_int(match.group("n")), match.group("unit")
    if amount is None:
        return False
    months = amount * 12 if unit.startswith("an") else amount
    return months > 3


@dataclass(frozen=True)
class RiskRule:
    code: str
    title: str
    severity: Severity
    patterns: tuple[str, ...]
    why: str
    mitigation: str
    excludes: tuple[str, ...] = ()
    negatable: bool = True
    check: Callable[[re.Match[str]], bool] | None = None


@dataclass(frozen=True)
class Evidence:
    chunk_id: str
    location: str
    doc_type: str
    excerpt: str


@dataclass
class RiskFinding:
    code: str
    title: str
    severity: Severity
    why: str
    mitigation: str
    evidence: list[Evidence] = field(default_factory=list)


RULES: tuple[RiskRule, ...] = (
    RiskRule(
        code="regie",
        title="Prestation en régie ou mise à disposition de personnel",
        severity="bloquant",
        patterns=(r"\ben regie\b", r"mise a disposition (de|du|d'un|des) (personnel|salarie|intervenant|consultant)"),
        excludes=(r"regie (d'avances|de recettes)",),
        why="Une Junior-Entreprise ne peut pas mettre d'étudiants à disposition (prêt de main-d'œuvre illicite).",
        mitigation="Ne répondre que si la prestation peut être requalifiée au forfait sur livrables ; poser la question à l'acheteur.",
    ),
    RiskRule(
        code="facturation_temps",
        title="Facturation au temps passé",
        severity="majeur",
        patterns=(r"(prix|taux|cout) (horaire|journalier)", r"au temps passe", r"par jour de presence"),
        why="Un prix au temps passé rapproche la mission d'une régie ; N7 facture au forfait en JEH.",
        mitigation="Proposer un forfait par livrable ; vérifier que le bordereau de prix l'accepte.",
    ),
    RiskRule(
        code="astreinte",
        title="Astreinte ou support 24 h / 24",
        severity="bloquant",
        patterns=(r"\bastreintes?\b", r"24 ?h ?(/|sur) ?24", r"\b24/7\b", r"7 ?j ?(/|sur) ?7",
                  r"tierce maintenance applicative", r"temps de retablissement"),
        excludes=(r"astreintes? (journalieres?|financieres?|de \d)",),
        why="Des étudiants ne peuvent pas assurer de permanence ni de délai de rétablissement garanti.",
        mitigation="Proposer une garantie de conformité limitée et un transfert de compétences en fin d'étude.",
    ),
    RiskRule(
        code="maintenance_longue",
        title="Maintenance ou exploitation sur plusieurs années",
        severity="majeur",
        patterns=(r"maintenance[^.]{0,60}(\d+|deux|trois|quatre|cinq) ans",
                  r"maintien en conditions? operationnelles?", r"\bmco\b"),
        why="Les mandats et les intervenants changent chaque année : un engagement pluriannuel n'est pas tenable.",
        mitigation="Limiter l'engagement à la durée de l'étude et à une garantie courte, chiffrée à part.",
    ),
    RiskRule(
        code="penalites_non_plafonnees",
        title="Pénalités de retard non plafonnées",
        severity="majeur",
        patterns=(r"penalites?[^.]{0,120}(ne sont pas|non|pas) plafonnees?",
                  r"penalites?[^.]{0,120}sans plafond", r"aucun plafond"),
        negatable=False,
        why="Un retard pourrait coûter plus que le montant de l'étude.",
        mitigation="Demander un plafond (5 à 10 % du montant HT) ; proposer un délai prudent, car il devient contractuel.",
    ),
    RiskRule(
        code="obligation_resultat",
        title="Obligation de résultat",
        severity="majeur",
        patterns=(r"obligation de resultats?",),
        why="Une Junior-Entreprise s'engage sur une obligation de moyens.",
        mitigation="Encadrer le résultat par des livrables et des critères de recette précis.",
    ),
    RiskRule(
        code="cession_pi",
        title="Cession totale ou exclusive des droits de propriété intellectuelle",
        severity="majeur",
        patterns=(r"cession (exclusive|totale|integrale|de l'ensemble des|de tous les) (des )?droits",
                  r"cedes? (a titre exclusif|l'ensemble des droits|tous les droits)",
                  r"option b[^.]{0,80}(propriete intellectuelle|droits d'auteur|droits de propriete)",
                  r"(propriete intellectuelle|droits d'auteur)[^.]{0,80}option b"),
        why="Céder tous les droits, y compris sur les briques génériques, empêche de les réutiliser.",
        mitigation="Céder les droits sur les livrables spécifiques après paiement intégral ; réserver le savoir-faire antérieur.",
    ),
    RiskRule(
        code="garantie_longue",
        title="Garantie de plus de trois mois",
        severity="majeur",
        patterns=(r"garantie[^.]{0,80}?\b(?P<n>\d+|un|une|deux|trois|six|douze) (?P<unit>ans?|mois)\b",),
        check=_warranty_too_long,
        why="La garantie court après le départ possible des intervenants.",
        mitigation="Chiffrer la période de garantie et prévoir la documentation et la passation pour la couvrir.",
    ),
    RiskRule(
        code="chiffre_affaires_minimum",
        title="Chiffre d'affaires minimum exigé",
        severity="majeur",
        patterns=(r"chiffre d'affaires[^.]{0,80}(minimum|minimal|au moins|superieur|egal ou superieur)",),
        why="Le chiffre d'affaires annuel d'une Junior-Entreprise peut être sous le seuil demandé.",
        mitigation="Vérifier le seuil exact ; à défaut, envisager un groupement ou ne pas répondre.",
    ),
    RiskRule(
        code="references_exigees",
        title="Nombre minimal de références exigé",
        severity="majeur",
        patterns=(r"(au moins|minimum( de)?) (\d+|deux|trois|quatre|cinq) references",
                  r"references (similaires|equivalentes) (exigees|obligatoires|imperatives)"),
        why="Sans références comparables, la candidature peut être écartée.",
        mitigation="Lister les études passées les plus proches (même filière, même type de livrable).",
    ),
    RiskRule(
        code="habilitation",
        title="Habilitation ou informations protégées",
        severity="bloquant",
        patterns=(r"habilitation (secret|confidentiel|defense|de securite)", r"secret (de la )?defense",
                  r"confidentiel defense", r"diffusion restreinte"),
        why="Les intervenants étudiants n'ont pas d'habilitation et ne peuvent pas l'obtenir dans les délais.",
        mitigation="Ne pas répondre, sauf si le périmètre protégé peut être exclu de la mission.",
    ),
    RiskRule(
        code="presence_continue",
        title="Présence continue chez l'acheteur",
        severity="majeur",
        patterns=(r"(sur site|dans (les|ses) locaux|en presentiel|sur place)[^.]{0,80}(quotidien|permanent|chaque jour|plein temps|temps plein|tous les jours)",
                  r"(quotidienne?|permanente?|plein temps|temps plein)[^.]{0,80}(sur site|dans (les|ses) locaux|sur place)"),
        why="Une présence continue sous la direction du client ressemble à une régie et n'est pas compatible avec les cours.",
        mitigation="Proposer des points d'avancement réguliers et un travail depuis l'école.",
    ),
    RiskRule(
        code="signature_electronique",
        title="Signature électronique exigée",
        severity="mineur",
        patterns=(r"signature electronique", r"certificat (de signature|qualifie|rgs|eidas)"),
        negatable=False,
        why="Sans certificat de signature valide au nom du signataire, l'offre ne peut pas être signée à temps.",
        mitigation="Vérifier dès maintenant le certificat du président ; son obtention prend une à deux semaines.",
    ),
    RiskRule(
        code="visite_obligatoire",
        title="Visite obligatoire",
        severity="mineur",
        patterns=(r"visite[^.]{0,60}obligatoire",),
        why="Sans visite, l'offre peut être irrecevable.",
        mitigation="Inscrire un membre à la visite et conserver l'attestation de visite.",
    ),
)
_COMPILED = [
    (rule, [_rx(p) for p in rule.patterns], [_rx(p) for p in rule.excludes]) for rule in RULES
]


def _location(meta: dict[str, Any]) -> str:
    start, end = meta.get("page_start"), meta.get("page_end")
    name = meta.get("source_file", "?")
    if start is None:
        return name
    return f"{name}, p. {start}" if start == end or end is None else f"{name}, p. {start}-{end}"


def _excerpt(text: str, start: int, end: int, width: int = 140) -> str:
    left, right = max(0, start - width), min(len(text), end + width)
    snippet = re.sub(r"\s+", " ", text[left:right]).strip()
    return ("…" if left else "") + snippet + ("…" if right < len(text) else "")


def _negated(folded: str, start: int) -> bool:
    window = folded[max(0, start - 40) : start]
    window = window.rsplit(".", 1)[-1]  # la négation doit être dans la même phrase
    return bool(_NEGATION.search(window))


def detect_risks(chunks: Sequence[dict[str, Any]]) -> list[RiskFinding]:
    """Risques trouvés dans les blocs d'un dossier, les plus graves d'abord. Les pièces
    prioritaires (Q&R, RC, cahiers des clauses) fournissent les extraits en premier."""
    ordered = sorted(chunks, key=lambda c: -int((c.get("metadata") or {}).get("precedence", 0)))
    findings: dict[str, RiskFinding] = {}
    for chunk in ordered:
        text = chunk["text"]
        folded = fold_same_length(text)
        meta = chunk.get("metadata") or {}
        for rule, patterns, excludes in _COMPILED:
            finding = findings.get(rule.code)
            if finding and len(finding.evidence) >= MAX_EVIDENCE:
                continue
            for pattern in patterns:
                match = next(
                    (
                        m
                        for m in pattern.finditer(folded)
                        if not any(x.search(folded, max(0, m.start() - 5), m.end() + 30) for x in excludes)
                        and not (rule.negatable and _negated(folded, m.start()))
                        and (rule.check is None or rule.check(m))
                    ),
                    None,
                )
                if match is None:
                    continue
                if finding is None:
                    finding = findings[rule.code] = RiskFinding(
                        rule.code, rule.title, rule.severity, rule.why, rule.mitigation
                    )
                finding.evidence.append(
                    Evidence(
                        chunk_id=str(chunk.get("id")),
                        location=_location(meta),
                        doc_type=str(meta.get("doc_type", "unknown")),
                        excerpt=_excerpt(text, match.start(), match.end()),
                    )
                )
                break
    return sorted(findings.values(), key=lambda f: SEVERITY_ORDER[f.severity])
