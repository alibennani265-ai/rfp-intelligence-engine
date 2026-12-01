"""Utilitaires de texte sans dépendance lourde (testables sans modèles)."""

import re
import unicodedata

# Ligne de table des matières : points de conduite suivis d'un numéro de page, ou rien d'autre que des points.
_TOC_LINE = re.compile(r"(\.{4,}|…{2,})\s*\d*\s*$")

_STOPWORDS = frozenset(
    """a au aux avec ce ces cette dans de des du elle elles en est et il ils je la le les leur leurs
    lui ma mais me mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses si son sont
    sur ta te tes toi ton tu un une vos votre vous y ont etre avoir ete sans sous entre vers chez
    comme plus ainsi dont ci cela ceci aussi tout tous toute toutes""".split()
)
_TOKEN = re.compile(r"[a-z0-9]+")


def is_toc_line(line: str) -> bool:
    """Vrai pour une entrée de table des matières (« 3. Titre ........ 12 »)."""
    return bool(_TOC_LINE.search(line.strip()))


def fold_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def tokenize_fr(text: str) -> list[str]:
    """Tokenisation BM25 adaptée au français : accents repliés, ponctuation retirée,
    mots vides supprimés, pluriel en -s/-x retiré (« pénalités » ≈ « pénalité »)."""
    tokens: list[str] = []
    for tok in _TOKEN.findall(fold_accents(text.replace("’", "'")).lower()):
        if tok in _STOPWORDS or (len(tok) == 1 and not tok.isdigit()):
            continue
        if len(tok) > 4 and tok.endswith(("s", "x")):
            tok = tok[:-1]
        tokens.append(tok)
    return tokens
