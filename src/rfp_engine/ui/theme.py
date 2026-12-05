"""Charte N7 Consulting et composants HTML de l'interface.

Une mise en page d'outil métier, sur le modèle du CRM de N7 : fond clair, filets fins, titres en
serif, angles nets, aucune ombre ni dégradé ; le marine porte le texte et les actions, l'or ne sert
qu'à signaler l'élément actif.
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    from streamlit.delta_generator import DeltaGenerator

ASSETS = Path(__file__).parent / "assets"
LOGO = str(ASSETS / "n7_logo.svg")
ICON = str(ASSETS / "n7_icon.svg")

NAVY = "#1E2B4D"
NAVY_SOFT = "#3B5B86"
INK = "#2A3550"
GOLD = "#EEB443"
GOLD_TEXT = "#C7871A"  # or lisible sur fond blanc
BG = "#F7F8FA"
LINE = "#E4E7EC"
MUTED = "#7A869A"
ACTIVE_BG = "#EAF0F8"
GREEN, AMBER, RED = "#1F7A4D", "#A86412", "#B42318"
AVATAR_TONES = (
    ("#E3F2EA", "#2F7D5B"), ("#FBF0D9", "#9A6B12"), ("#E6ECFA", "#3556A8"),
    ("#F1E7F5", "#7A3E8F"), ("#E3EFF5", "#2F6F8F"),
)
VERDICT_STYLE = {
    "GO": ("go", GREEN, "GO"),
    "GO sous conditions": ("cond", AMBER, "GO sous conditions"),
    "NO-GO": ("nogo", RED, "NO-GO"),
}
SEVERITY_COLORS = {"bloquant": RED, "majeur": AMBER, "mineur": "#4B5563"}

JOURNEY = ("Importer le dossier", "Analyser", "Décider", "Préparer la réponse")
ANALYSIS_STEPS = (
    "Identité du marché", "Dates clés", "Critères de jugement", "Exécution", "Prix et paiement",
    "Pièces à fournir", "Risques CNJE et juridiques", "Chiffrage et équipe", "Méthodologie", "Synthèse",
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Outfit:wght@400;500;600;700&display=swap');
html, body, .stApp, p, li, label, button, input, textarea, td, th, a, span, div {{
  font-family: 'Outfit', 'Helvetica Neue', Arial, sans-serif;
}}
.stApp {{ background: {BG}; color: {INK}; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stMainMenu"], .stAppDeployButton,
#MainMenu, [data-testid="stStatusWidget"] {{ display: none !important; }}
.block-container {{ padding: 0 3rem 3rem; max-width: none; }}
h1, h2, h3, h4 {{ color: {NAVY}; font-weight: 600; letter-spacing: 0; }}
p, li {{ color: {INK}; }}
a {{ color: {NAVY}; }}

/* Barre latérale */
[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid {LINE}; }}
[data-testid="stSidebarHeader"] {{ padding: 1.6rem 1.4rem 1.3rem; border-bottom: 1px solid {LINE}; margin-bottom: .8rem; }}
[data-testid="stSidebarHeader"] img {{ height: 3rem !important; max-width: 100%; }}
[data-testid="stNavSectionHeader"] {{ color: {MUTED}; text-transform: uppercase; font-size: .7rem;
  letter-spacing: .1em; font-weight: 600; margin-top: 1rem; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 6px; padding: .55rem .9rem; margin: .1rem .4rem; }}
[data-testid="stSidebarNavLink"] span {{ color: {INK}; font-weight: 500; font-size: 1rem; }}
[data-testid="stSidebarNavLink"]:hover {{ background: {BG}; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: {ACTIVE_BG}; box-shadow: inset 3px 0 0 {GOLD}; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: {NAVY}; font-weight: 600; }}
[data-testid="stSidebarUserContent"] {{ padding-top: .4rem; }}
.n7-side-label {{ color: {MUTED}; text-transform: uppercase; font-size: .7rem; letter-spacing: .1em;
  font-weight: 600; margin: .9rem 0 .35rem; }}
.n7-side-card {{ border-left: 3px solid {GOLD}; padding: .2rem 0 .2rem .8rem; margin-bottom: .6rem; }}
.n7-side-card b {{ color: {NAVY}; display: block; line-height: 1.3; font-weight: 600; }}
.n7-side-card span {{ color: {MUTED}; font-size: .85rem; }}

/* Bandeau du haut : fil d'Ariane */
.n7-topbar {{ margin: 0 -3rem 1.8rem; padding: 1.15rem 3rem; background: #FFFFFF; border-bottom: 1px solid {LINE};
  color: {MUTED}; font-size: .95rem; }}
.n7-topbar b {{ color: {NAVY}; font-weight: 600; }}
.n7-topbar .sep {{ margin: 0 .5rem; color: #B3BBC8; }}

/* Boutons : marine pour l'action principale, sobres pour le reste, angles nets */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, .stLinkButton > a {{
  border-radius: 4px; font-weight: 500; padding: .5rem 1.1rem; min-height: 2.5rem; box-shadow: none;
  transition: background .12s ease, border-color .12s ease; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
[class*="st-key-gold"] button {{ background: {NAVY} !important; border: 1px solid {NAVY} !important;
  color: #FFFFFF !important; }}
.stButton > button[kind="primary"]:hover, [class*="st-key-gold"] button:hover {{ background: #16213C !important; }}
.stButton > button[kind="primary"] p, [class*="st-key-gold"] button p {{ color: #FFFFFF; font-weight: 500; }}
.stButton > button[kind="secondary"], .stDownloadButton > button {{
  background: #FFFFFF; border: 1px solid {LINE}; color: {NAVY}; }}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{
  border-color: {NAVY}; color: {NAVY}; background: #FFFFFF; }}
.stButton > button[kind="tertiary"] {{ color: {NAVY}; font-weight: 500; padding: .25rem 0; min-height: 0; }}
.stButton > button[kind="tertiary"]:hover {{ color: {GOLD_TEXT}; }}
[class*="st-key-wide"] button, [class*="st-key-card-sugg"] button, [class*="st-key-card-edit"] button {{ width: 100%; }}
[class*="st-key-card-sugg"] button, [class*="st-key-card-edit"] button {{ justify-content: flex-start; text-align: left;
  min-height: 3.2rem; }}

/* Onglets : texte souligné d'or sur l'élément actif */
[data-testid="stButtonGroup"]:has(button[data-variant="segmented_control"]) {{ background: transparent;
  border: none; border-bottom: 1px solid {LINE}; border-radius: 0; padding: 0; gap: 1.8rem; box-shadow: none; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] {{
  border: none !important; border-radius: 0 !important; font-weight: 500; padding: .7rem .1rem !important;
  color: {MUTED}; background: transparent !important; box-shadow: none !important; margin-bottom: -1px;
  border-bottom: 2px solid transparent !important; min-height: 0; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:hover {{ color: {NAVY}; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] {{
  color: {GOLD_TEXT} !important; border-bottom-color: {GOLD} !important; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] p {{
  color: {GOLD_TEXT}; font-weight: 600; }}
/* Filtres : pastilles discrètes */
[data-testid="stButtonGroup"] button[data-variant="pills"] {{ border: none !important; border-radius: 6px !important;
  background: transparent; color: {MUTED}; font-weight: 500; padding: .45rem .9rem; box-shadow: none; }}
[data-testid="stButtonGroup"] button[data-variant="pills"][aria-checked="true"] {{ background: {ACTIVE_BG} !important;
  color: {NAVY} !important; }}
[data-testid="stButtonGroup"] button[data-variant="pills"][aria-checked="true"] p {{ color: {NAVY}; font-weight: 600; }}

/* Champs */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"], [data-testid="stSelectbox"] > div > div {{
  border-radius: 4px !important; background: #FFFFFF; }}
[data-testid="stWidgetLabel"] p {{ color: {NAVY}; font-weight: 500; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: 4px; border: 1px dashed #B9C2D0; background: #FFFFFF;
  padding: 2.4rem 1.2rem; }}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: {NAVY}; }}

/* Blocs : les conteneurs nommés « panel-… » */
[class*="st-key-panel-"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 6px; padding: 1.3rem 1.5rem; }}

/* Indicateurs */
[data-testid="stDataFrame"] {{ border: 1px solid {LINE}; border-radius: 4px; overflow: hidden; }}
[data-testid="stExpander"] details {{ border-radius: 4px; border-color: {LINE}; background: #FFFFFF; }}
[data-testid="stExpander"] summary p {{ color: {NAVY}; font-weight: 500; }}
[data-testid="stAlert"] {{ border-radius: 4px; }}
[data-testid="stProgress"] > div > div > div {{ border-radius: 0; }}

/* Assistant */
[data-testid="stChatMessage"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 6px;
  padding: 1rem 1.25rem; margin-bottom: .6rem; }}
[data-testid="stChatInput"] {{ border-radius: 6px; }}
[data-testid="stChatInput"] > div {{ border-radius: 6px; }}

/* Composants N7 */
.n7-title {{ font-family: 'DM Serif Display', Georgia, serif !important; font-size: 2.6rem !important; font-weight: 400;
  color: {NAVY}; margin: 0; line-height: 1.1; }}
.n7-sub {{ color: {MUTED}; font-size: 1rem !important; margin: .4rem 0 1.4rem; }}
.n7-eyebrow {{ color: {MUTED}; font-size: .72rem; font-weight: 600; letter-spacing: .1em; text-transform: uppercase;
  margin-bottom: .3rem; }}
.n7-h {{ font-size: 1.02rem; font-weight: 600; color: {NAVY}; margin: 0 0 .1rem; }}
.n7-hsub {{ color: {MUTED}; font-size: .88rem; margin: 0 0 .9rem; }}
.n7-muted {{ color: {MUTED}; font-size: .9rem; }}
.n7-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); background: #FFFFFF;
  border: 1px solid {LINE}; border-radius: 6px; margin: .2rem 0 1.6rem; }}
.n7-kpi {{ padding: 1rem 1.3rem; border-left: 1px solid {LINE}; }}
.n7-kpi:first-child {{ border-left: none; }}
.n7-kpi .l {{ color: {MUTED}; font-weight: 500; font-size: .82rem; display: flex; align-items: center; gap: .45rem; }}
.n7-kpi .l::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%; background: {LINE}; }}
.n7-kpi .v {{ font-size: 1.6rem; font-weight: 600; color: {NAVY}; line-height: 1.2; margin-top: .25rem; }}
.n7-kpi.go .l::before {{ background: {GREEN}; }} .n7-kpi.cond .l::before {{ background: {AMBER}; }}
.n7-kpi.nogo .l::before {{ background: {RED}; }} .n7-kpi.gold .l::before {{ background: {GOLD}; }}
.n7-avatar {{ display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; flex: none;
  font-weight: 600; letter-spacing: .02em; }}
.n7-pill {{ display: inline-block; padding: .14rem .5rem; border-radius: 3px; background: #EFF2F6;
  color: {INK}; font-weight: 500; font-size: .8rem; margin: .1rem .3rem .1rem 0; white-space: nowrap; }}
.n7-pill.go {{ background: #E5F2EB; color: {GREEN}; }}
.n7-pill.cond {{ background: #FBEFDC; color: {AMBER}; }}
.n7-pill.nogo {{ background: #FBE7E5; color: {RED}; }}
.n7-pill.gold {{ background: #FBF0D9; color: #8A5D0E; }}
.n7-hr {{ border: none; border-top: 1px solid {LINE}; margin: .8rem 0; }}
.n7-head {{ display: flex; gap: 1rem; align-items: center; }}
.n7-head h2 {{ font-family: 'DM Serif Display', Georgia, serif !important; margin: 0; font-size: 2.1rem; font-weight: 400;
  padding: 0; line-height: 1.15; }}
.n7-head p {{ margin: .25rem 0 0; color: {MUTED}; }}
.n7-verdict {{ background: #FFFFFF; border: 1px solid {LINE}; border-left: 4px solid; border-radius: 6px;
  padding: 1.2rem 1.4rem; }}
.n7-verdict .label {{ font-size: .72rem; text-transform: uppercase; letter-spacing: .1em; color: {MUTED}; font-weight: 600; }}
.n7-verdict .top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: .2rem .8rem; }}
.n7-verdict .value {{ font-family: 'DM Serif Display', Georgia, serif !important; font-size: 2rem; line-height: 1.15;
  margin-top: .3rem; }}
.n7-verdict .score {{ font-size: 1.15rem; font-weight: 600; color: {NAVY}; white-space: nowrap; }}
.n7-verdict .blocking {{ margin-top: .7rem; font-size: .9rem; color: {RED}; }}
.n7-axis h4 {{ display: flex; justify-content: space-between; margin: 0 0 .5rem; font-size: 1rem; font-weight: 600; padding: 0; }}
.n7-axis h4 span {{ color: {MUTED}; font-weight: 500; }}
.n7-bar {{ height: 4px; background: #EEF1F5; overflow: hidden; margin: 0 0 .7rem; }}
.n7-bar > span {{ display: block; height: 100%; }}
.n7-factor {{ display: flex; gap: .8rem; font-size: .9rem; color: {INK}; padding: .3rem 0; border-top: 1px solid #F0F2F5; }}
.n7-factor b {{ flex: none; min-width: 2.4rem; font-weight: 600; text-align: right; }}
.n7-sev {{ display: inline-block; padding: .1rem .45rem; border-radius: 3px; font-size: .7rem; font-weight: 600;
  text-transform: uppercase; letter-spacing: .05em; margin-right: .6rem; border: 1px solid currentColor; }}
.n7-excerpt {{ border-left: 2px solid {GOLD}; padding: .35rem .9rem; color: {INK}; font-size: .88rem; margin: .5rem 0; }}
.n7-excerpt .where {{ color: {MUTED}; font-size: .78rem; font-weight: 500; display: block; margin-bottom: .15rem; }}
.n7-hero {{ padding: .4rem 0 1.2rem; }}
.n7-hero h2 {{ font-family: 'DM Serif Display', Georgia, serif !important; font-size: 1.9rem; font-weight: 400;
  margin: 0 0 .3rem; }}
.n7-hero p {{ color: {MUTED}; }}

/* Tableau des dossiers */
.n7-th {{ color: {MUTED}; font-size: .82rem; font-weight: 600; padding: .2rem 0 .6rem; }}
[class*="st-key-row-"] {{ border-top: 1px solid {LINE}; padding: .55rem 0; }}
[class*="st-key-row-"]:hover {{ background: #FBFCFD; }}
.n7-cell-name {{ display: flex; align-items: center; gap: .8rem; }}
.n7-cell-name b {{ color: {NAVY}; font-weight: 600; display: block; line-height: 1.3; }}
.n7-cell-name small {{ color: {MUTED}; font-size: .85rem; display: -webkit-box; -webkit-line-clamp: 1;
  -webkit-box-orient: vertical; overflow: hidden; }}
.n7-cell {{ color: {INK}; font-size: .95rem; }}
.n7-cell.muted {{ color: {MUTED}; }}

/* Parcours */
.n7-stepper {{ display: flex; align-items: center; margin: 1.2rem 0 .4rem; flex-wrap: wrap; row-gap: .4rem; }}
.n7-step {{ display: flex; align-items: center; gap: .5rem; color: {MUTED}; font-size: .9rem; font-weight: 500;
  padding-bottom: .35rem; border-bottom: 2px solid transparent; }}
.n7-step b {{ display: inline-flex; width: 1.35rem; height: 1.35rem; border-radius: 50%; align-items: center;
  justify-content: center; border: 1px solid #C5CCD8; color: {MUTED}; font-size: .72rem; font-weight: 600; }}
.n7-step.done {{ color: {NAVY}; }} .n7-step.done b {{ background: {NAVY}; border-color: {NAVY}; color: #fff; }}
.n7-step.current {{ color: {NAVY}; font-weight: 600; border-bottom-color: {GOLD}; }}
.n7-step.current b {{ border-color: {NAVY}; color: {NAVY}; }}
.n7-step-sep {{ width: 2.2rem; height: 1px; background: #D3D9E2; margin: 0 .8rem .35rem; }}
.n7-guide {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1.4rem; }}
.n7-guide > div {{ border-top: 2px solid {NAVY}; padding-top: .8rem; }}
.n7-guide .num {{ color: {GOLD_TEXT}; font-weight: 600; font-size: .85rem; }}
.n7-guide h4 {{ margin: .2rem 0 .25rem; font-size: 1.02rem; padding: 0; }}
.n7-guide p {{ margin: 0; color: {MUTED}; font-size: .9rem; }}
.n7-progress {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 0 1.6rem; }}
.n7-progress div {{ padding: .35rem 0; color: #A3ADBD; border-bottom: 1px solid #F0F2F5; }}
.n7-progress .done {{ color: {INK}; }} .n7-progress .current {{ color: {NAVY}; font-weight: 600; }}

/* Méthodologie */
.n7-item {{ padding: .75rem 0 .5rem; border-top: 1px solid {LINE}; }}
.n7-item:first-of-type {{ border-top: none; padding-top: .2rem; }}
.n7-item b {{ color: {NAVY}; font-weight: 600; }}
.n7-item ul {{ margin: .4rem 0 0 1.1rem; padding: 0; }} .n7-item li {{ margin: .15rem 0; color: {INK}; }}
</style>
"""


# ------------------------------------------------------------------ conteneurs


def panel(key: str) -> DeltaGenerator:
    """Bloc blanc à filet fin (stylé par la clé « panel-… »)."""
    return st.container(key=f"panel-{key}")


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ------------------------------------------------------------------ textes


def initials(name: str) -> str:
    words = [w for w in re.split(r"[\s\-_'’]+", name) if w and w[0].isalnum()]
    if not words:
        return "AO"
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


def topbar(*crumbs: str) -> None:
    """Bandeau blanc du haut de page avec le fil d'Ariane : « Appels d'offres › Analyse »."""
    parts = [escape(c) for c in crumbs]
    trail = '<span class="sep">›</span>'.join([*parts[:-1], f"<b>{parts[-1]}</b>"]) if parts else ""
    html(f'<div class="n7-topbar">{trail}</div>')


def page_title(title: str, subtitle: str, eyebrow: str = "") -> str:
    top = f'<div class="n7-eyebrow">{escape(eyebrow)}</div>' if eyebrow else ""
    return f'{top}<div class="n7-title">{escape(title)}</div><div class="n7-sub">{escape(subtitle)}</div>'


def heading(title: str, subtitle: str = "") -> str:
    sub = f'<p class="n7-hsub">{escape(subtitle)}</p>' if subtitle else '<div style="height:.5rem"></div>'
    return f'<p class="n7-h">{escape(title)}</p>{sub}'


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes} min {secs:02d} s" if minutes else f"{secs} s"


# ------------------------------------------------------------------ éléments


def avatar(name: str, size: int = 36) -> str:
    """Pastille ronde aux initiales, teinte stable pour un même nom (comme dans le CRM)."""
    bg, fg = AVATAR_TONES[sum(map(ord, name)) % len(AVATAR_TONES)]
    return (
        f'<span class="n7-avatar" style="width:{size}px;height:{size}px;background:{bg};color:{fg};'
        f'font-size:{size * 0.36:.0f}px">{escape(initials(name))}</span>'
    )


def tile(name: str, small: bool = False) -> str:
    return avatar(name, 48 if small else 56)


def pill(text: str, kind: str = "") -> str:
    return f'<span class="n7-pill {kind}">{escape(text)}</span>'


def verdict_pill(verdict: str | None) -> str:
    if not verdict:
        return pill("À analyser")
    kind, _, label = VERDICT_STYLE.get(verdict, ("", NAVY, verdict))
    return pill(label, kind)


def deadline_pill(days_left: int | None) -> str:
    if days_left is None:
        return ""
    if days_left < 0:
        return pill("Clos", "nogo")
    return pill(f"J-{days_left}", "gold" if days_left <= 7 else "")


def kpis(items: list[tuple[str, str, str]]) -> str:
    """Rangée d'indicateurs : (valeur, libellé, teinte parmi go/cond/nogo/gold/'')."""
    cells = "".join(
        f'<div class="n7-kpi {tone}"><div class="v">{escape(value)}</div><div class="l">{escape(label)}</div></div>'
        for value, label, tone in items
    )
    return f'<div class="n7-kpis">{cells}</div>'


def verdict_card(decision: dict[str, Any]) -> str:
    _, color, label = VERDICT_STYLE.get(decision["verdict"], ("", NAVY, decision["verdict"]))
    blocking = ""
    if decision.get("blocking"):
        blocking = f'<div class="blocking">Bloquant : {escape(" ; ".join(decision["blocking"]))}</div>'
    return (
        f'<div class="n7-verdict" style="border-left-color:{color}"><div class="label">Recommandation</div>'
        f'<div class="top"><div class="value" style="color:{color}">{escape(label)}</div>'
        f'<div class="score">{decision["overall"]}/100</div></div>{blocking}</div>'
    )


def _bar_color(score: int) -> str:
    return GREEN if score >= 65 else AMBER if score >= 45 else RED


def axis_card(axis: dict[str, Any]) -> str:
    score = int(axis["score"])
    factors = "".join(
        f'<div class="n7-factor"><b style="color:{GREEN if f["delta"] > 0 else RED if f["delta"] < 0 else MUTED}">'
        f'{f["delta"]:+d}</b>{escape(f["label"])}</div>'
        for f in axis["factors"]
    )
    return (
        f'<div class="n7-axis"><h4>{escape(axis["name"])}<span>{score}/100</span></h4>'
        f'<div class="n7-bar"><span style="width:{score}%;background:{_bar_color(score)}"></span></div>'
        f"{factors}</div>"
    )


def severity(level: str) -> str:
    return f'<span class="n7-sev" style="color:{SEVERITY_COLORS.get(level, NAVY)}">{escape(level)}</span>'


def excerpt(where: str, text: str) -> str:
    return f'<div class="n7-excerpt"><span class="where">{escape(where)}</span>{escape(text)}</div>'


# ------------------------------------------------------------------ parcours


def stepper(current: int) -> str:
    """Où en est le dossier : `current` est l'étape en cours (0 à 3 ; 4 = tout est fait)."""
    items = []
    for i, label in enumerate(JOURNEY):
        status = "done" if i < current else "current" if i == current else ""
        mark = "✓" if i < current else str(i + 1)
        if i:
            items.append('<span class="n7-step-sep"></span>')
        items.append(f'<div class="n7-step {status}"><b>{mark}</b>{escape(label)}</div>')
    return f'<div class="n7-stepper">{"".join(items)}</div>'


def guide(steps: list[tuple[str, str]]) -> str:
    """Mode d'emploi en étapes numérotées : (titre, explication)."""
    cells = "".join(
        f'<div><span class="num">Étape {i}</span><h4>{escape(title)}</h4><p>{escape(text)}</p></div>'
        for i, (title, text) in enumerate(steps, start=1)
    )
    return f'<div class="n7-guide">{cells}</div>'


def progress_steps(progress: float) -> str:
    """Étapes de l'analyse : faites, en cours, à venir (la progression vaut index / nombre d'étapes)."""
    current = min(len(ANALYSIS_STEPS) - 1, round(progress * len(ANALYSIS_STEPS)))
    rows = []
    for i, label in enumerate(ANALYSIS_STEPS):
        if i < current:
            rows.append(f'<div class="done">✓ {escape(label)}</div>')
        elif i == current:
            rows.append(f'<div class="current">→ {escape(label)}…</div>')
        else:
            rows.append(f"<div>{escape(label)}</div>")
    return f'<div class="n7-progress">{"".join(rows)}</div>'


def method_item(item: dict[str, Any]) -> str:
    points = "".join(f"<li>{escape(p)}</li>" for p in item["points"])
    listing = f"<ul>{points}</ul>" if points else ""
    jeh = pill(f"{item['jeh']} JEH", "gold")
    return (
        f'<div class="n7-item"><b>{escape(item["code"])} · {escape(item["title"])}</b> '
        f'{pill(item["weeks_label"])}{jeh}{listing}</div>'
    )
