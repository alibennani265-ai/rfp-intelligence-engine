"""Classification des pièces d'un dossier de consultation (DCE).

Module pur (sans modèle ni I/O) : le type d'une pièce est déduit de son nom de fichier,
puis, à défaut, des premières lignes de son contenu. Le type pilote la priorité des
sources (une réponse aux questions ou un avenant prime sur le règlement initial) et
distingue les pièces fournies par l'acheteur de celles que le candidat doit remplir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from rfp_engine.ingestion.text_utils import fold_accents


class DocType(StrEnum):
    RC = "rc"  # règlement de la consultation
    CCTP = "cctp"  # cahier des clauses techniques particulières
    CCAP = "ccap"  # cahier des clauses administratives particulières
    CCP = "ccp"  # cahier des clauses particulières (valant CCTP + CCAP)
    AE = "ae"  # acte d'engagement
    PRICE_FORM = "price_form"  # DPGF, BPU, DQE, bordereau de prix
    QA = "qa"  # liste des questions / réponses
    AMENDMENT = "amendment"  # avenant, modification du DCE
    CANDIDATURE_FORM = "candidature_form"  # DC1, DC2, DC4, DUME, cadre de candidature
    DECLARATION = "declaration"  # attestations, déclarations sur l'honneur, pouvoirs
    ANNEX = "annex"  # plans, programmes, descriptifs techniques
    UNKNOWN = "unknown"


DOC_TYPE_LABELS: dict[DocType, str] = {
    DocType.RC: "Règlement de la consultation (RC)",
    DocType.CCTP: "Clauses techniques (CCTP)",
    DocType.CCAP: "Clauses administratives (CCAP)",
    DocType.CCP: "Clauses particulières (CCP)",
    DocType.AE: "Acte d'engagement (AE)",
    DocType.PRICE_FORM: "Bordereau de prix (DPGF/BPU/DQE)",
    DocType.QA: "Questions / réponses",
    DocType.AMENDMENT: "Modification du DCE",
    DocType.CANDIDATURE_FORM: "Formulaire de candidature",
    DocType.DECLARATION: "Attestation / déclaration",
    DocType.ANNEX: "Annexe",
    DocType.UNKNOWN: "Pièce non identifiée",
}

# (type, motifs sur le nom de fichier replié : minuscules, sans accents, séparateurs → espaces)
_FILENAME_RULES: list[tuple[DocType, tuple[str, ...]]] = [
    (DocType.AMENDMENT, (r"\bavenant", r"\bmodif", r"\berratum", r"\brectificatif")),
    (DocType.QA, (r"\bliste q ?r\b", r"\bq ?(et|&) ?r\b", r"\bquestions? ?reponses?", r"\bfaq\b")),
    (DocType.PRICE_FORM, (r"\bdpgf\b", r"\bbpu\b", r"\bdqe\b", r"\bbordereau", r"\bdecomposition du prix")),
    (DocType.CANDIDATURE_FORM, (r"\bdc ?[124]\b", r"\bdume\b", r"\bcadre de candidature", r"\bdc[124]\b")),
    (DocType.DECLARATION, (r"\battestation", r"\bdeclaration", r"\bpouvoir", r"\bhonneur")),
    (DocType.AE, (r"\bae\b", r"\bacte d engagement")),
    (DocType.CCTP, (r"\bcctp\b",)),
    (DocType.CCAP, (r"\bccap\b",)),
    (DocType.CCP, (r"\bccp\b", r"\bcahier des clauses particulieres")),
    (DocType.RC, (r"\brc\b", r"\breglement de (la )?consultation")),
    (DocType.ANNEX, (r"\bplan\b", r"\bprogramme", r"\bdescriptif", r"\bannexe", r"\bnotice")),
]

# Pièces que le candidat doit remplir, signer ou joindre (base de la checklist automatique).
_CANDIDATE_TYPES = frozenset(
    {DocType.AE, DocType.PRICE_FORM, DocType.CANDIDATURE_FORM, DocType.DECLARATION}
)

# Plus le rang est élevé, plus la pièce prime en cas de contradiction avec une autre.
_PRECEDENCE: dict[DocType, int] = {
    DocType.QA: 5,
    DocType.AMENDMENT: 5,
    DocType.RC: 4,
    DocType.CCAP: 3,
    DocType.CCP: 3,
    DocType.CCTP: 3,
    DocType.AE: 2,
    DocType.PRICE_FORM: 2,
    DocType.CANDIDATURE_FORM: 1,
    DocType.DECLARATION: 1,
    DocType.ANNEX: 1,
    DocType.UNKNOWN: 0,
}

_CONTENT_RULES: list[tuple[DocType, str]] = [
    (DocType.RC, r"reglement de (la )?consultation"),
    (DocType.CCTP, r"clauses techniques particulieres"),
    (DocType.CCAP, r"clauses administratives particulieres"),
    (DocType.AE, r"acte d engagement"),
    (DocType.PRICE_FORM, r"decomposition du prix|bordereau des prix|detail quantitatif"),
    (DocType.QA, r"questions? ?(et|/) ?reponses?"),
]

_DATE_IN_NAME = re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)")


@dataclass(frozen=True)
class Classification:
    doc_type: DocType
    confidence: float  # 1.0 : nom de fichier explicite ; 0.6 : déduit du contenu ; 0 : inconnu
    reason: str


def _fold_name(filename: str) -> str:
    stem = filename.rsplit(".", 1)[0]
    return re.sub(r"[\s_\-()\[\]]+", " ", fold_accents(stem).lower()).strip()


def classify(filename: str, text_head: str = "") -> Classification:
    """Type d'une pièce d'après son nom, puis d'après le début de son contenu."""
    name = _fold_name(filename)
    for doc_type, patterns in _FILENAME_RULES:
        for pattern in patterns:
            if re.search(pattern, name):
                return Classification(doc_type, 1.0, f"nom de fichier ~ /{pattern}/")
    head = re.sub(r"[\s'’\-]+", " ", fold_accents(text_head[:2000]).lower())
    for doc_type, pattern in _CONTENT_RULES:
        if re.search(pattern, head):
            return Classification(doc_type, 0.6, f"contenu ~ /{pattern}/")
    return Classification(DocType.UNKNOWN, 0.0, "aucun indice")


def precedence(doc_type: DocType) -> int:
    return _PRECEDENCE[doc_type]


def is_candidate_form(doc_type: DocType) -> bool:
    """Vrai si la pièce doit être complétée / signée / jointe par le candidat."""
    return doc_type in _CANDIDATE_TYPES


def date_from_filename(filename: str) -> date | None:
    """Date jj mm aa glissée dans un nom (« Liste_QR_A2026035_181126.pdf » → 18/11/2026)."""
    for day, month, year in _DATE_IN_NAME.findall(filename):
        d, m, y = int(day), int(month), 2000 + int(year)
        try:
            return date(y, m, d)
        except ValueError:
            continue
    return None
