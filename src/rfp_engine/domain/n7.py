"""Ce que le moteur sait de N7 Consulting : tarif, capacité, filières, Business Units.

Source unique pour le chiffrage et le choix des intervenants. Les données internes
(historique des études, prix réels) restent dans `data/private/` et ne sont jamais
versionnées.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from rfp_engine.ingestion.text_utils import fold_accents

JEH_PRICE_HT = 500  # € HT par Jour-Étude Homme
HOURS_PER_JEH = 15  # un JEH ≈ 15 h de travail, réparties sur une semaine
JEH_PER_CONSULTANT_WEEK = 1  # un intervenant étudiant fournit environ 1 JEH par semaine
MAX_CONSULTANTS = 4  # au-delà, le pilotage d'une étude par la JE devient risqué
MIN_VIABLE_JEH = 3  # en dessous, le coût de réponse dépasse souvent la marge
# Mentions légales de bas de page des devis N7
LEGAL_FOOTER = (
    (
        "N7 Consulting, Junior-Entreprise – Association régie par la loi de 1901 – "
        "Membre de la Confédération Nationale des Junior-Entreprises"
    ),
    (
        "Junior-Entreprise de l'ENSEEIHT, 2 rue Charles Camichel, 31071 Toulouse Cedex – 05 34 32 20 99 – "
        "contact@n7consulting.fr – www.n7consulting.fr"
    ),
    "N° SIRET : 344 162 490 00017 – APE : 7112B – TVA : FR82.344.162.490",
)
# Conventions du devis N7
FRAMING_JEH = 1  # cadrage et analyse de l'existant, en début d'étude
CLOSING_JEH = 1  # rapport final et restitution, en fin d'étude
STRUCTURE_FEE_RATE = 0.05  # frais de structure sur la prestation HT, obligatoires
VAT_RATE = 0.20  # TVA indicative, sur les encaissements


@dataclass(frozen=True)
class Filiere:
    code: str
    nom: str
    profil: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class BusinessUnit:
    nom: str
    filieres: tuple[str, ...]


FILIERES: dict[str, Filiere] = {
    "SN": Filiere(
        code="SN",
        nom="Sciences du Numérique",
        profil="Développement logiciel et web, data, IA, cloud, cybersécurité, réseaux",
        keywords=(
            "logiciel", "application", "web", "site web", "site internet", "api", "base de donnees", "donnees",
            "data", "intelligence artificielle", "ia", "machine learning", "algorithme",
            "cloud", "cybersecurite", "reseau", "numerique", "developpement", "interface",
            "mobile", "jeu", "tableau de bord", "informatique", "serveur", "code",
        ),
    ),
    "3EA": Filiere(
        code="3EA",
        nom="Électronique, Énergie électrique, Automatique",
        profil="Systèmes embarqués, capteurs, électronique de puissance, automatique, signal",
        keywords=(
            "electronique", "embarque", "automatique", "capteur", "signal", "puissance",
            "fpga", "robot", "drone", "iot", "commande", "electrique", "instrumentation",
            "microcontroleur", "carte electronique", "batterie", "moteur", "automate",
        ),
    ),
    "MF2E": Filiere(
        code="MF2E",
        nom="Mécanique des Fluides, Énergie, Environnement",
        profil="Simulation des écoulements, hydraulique, thermique, énergie, environnement",
        keywords=(
            "hydraulique", "fluide", "ecoulement", "cfd", "thermique", "energie",
            "environnement", "hydrologie", "inondation", "ruissellement", "crue", "eau",
            "simulation", "modelisation", "climat", "carbone", "acv", "aerodynamique",
            "bassin", "pluie", "debit",
        ),
    ),
}

BUSINESS_UNITS: tuple[BusinessUnit, ...] = (
    BusinessUnit("Digital & Data", ("SN",)),
    BusinessUnit("Ingénierie", ("3EA", "MF2E")),
    BusinessUnit("Éco-Ingénierie", ("MF2E",)),
)

CNJE_PRINCIPLES = (
    "Forfait sur livrables uniquement : ni régie, ni mise à disposition de personnel.",
    "Obligation de moyens, jamais de résultat ; pas d'astreinte ni de maintenance pluriannuelle.",
    "Pénalités de retard plafonnées ; cession des droits après paiement intégral.",
    "L'étude doit apporter une plus-value pédagogique aux étudiants intervenants.",
)


@dataclass(frozen=True)
class FiliereMatch:
    code: str
    score: int
    keywords: tuple[str, ...]


def match_filieres(text: str) -> list[FiliereMatch]:
    """Filières dont le vocabulaire apparaît dans le texte, de la plus à la moins citée."""
    folded = " " + re.sub(r"[^a-z0-9]+", " ", fold_accents(text).lower()) + " "
    matches = []
    for filiere in FILIERES.values():
        found = {kw: folded.count(f" {kw} ") + folded.count(f" {kw}s ") for kw in filiere.keywords}
        hits = {kw: n for kw, n in found.items() if n}
        if hits:
            top = tuple(sorted(hits, key=hits.get, reverse=True)[:5])
            matches.append(FiliereMatch(filiere.code, sum(hits.values()), top))
    return sorted(matches, key=lambda m: m.score, reverse=True)


def business_units_for(filieres: list[str]) -> list[str]:
    return [bu.nom for bu in BUSINESS_UNITS if set(bu.filieres) & set(filieres)]


def price_ht(jeh: int) -> int:
    return jeh * JEH_PRICE_HT


def consultants_needed(jeh: int, weeks: float | None) -> int | None:
    """Intervenants nécessaires pour fournir `jeh` dans le délai, à 1 JEH par semaine chacun."""
    if not weeks or weeks <= 0:
        return None
    return max(1, math.ceil(jeh / (weeks * JEH_PER_CONSULTANT_WEEK)))


def structure_fee_ht(prestation_ht: float) -> int:
    """Frais de structure (5 % de la prestation HT), arrondis à l'euro."""
    return round(prestation_ht * STRUCTURE_FEE_RATE)
