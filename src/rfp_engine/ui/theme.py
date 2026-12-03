"""Charte N7 Consulting (bleu marine, or, fond bleuté) et composants HTML de l'interface."""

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
GOLD = "#EEB443"
GOLD_DARK = "#E0A42F"
BG = "#F5F7FB"
LINE = "#E6EBF2"
MUTED = "#6B7A99"
GREEN, AMBER, RED = "#15803D", "#B45309", "#B91C1C"
VERDICT_STYLE = {
    "GO": ("go", GREEN, "GO"),
    "GO sous conditions": ("cond", AMBER, "GO sous conditions"),
    "NO-GO": ("nogo", RED, "NO-GO"),
}
SEVERITY_COLORS = {"bloquant": RED, "majeur": AMBER, "mineur": "#4B5563"}

JOURNEY = ("Importer le dossier", "Analyser", "Décider", "Préparer la réponse")
ANALYSIS_STEPS = (
    "Identité du marché", "Dates clés", "Critères de jugement", "Exécution", "Prix et paiement",
    "Pièces à fournir", "Risques CNJE et juridiques", "Chiffrage et équipe", "Méthodologie et devis", "Synthèse",
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap');
html, body, .stApp, h1, h2, h3, h4, h5, h6, p, li, label, button, input, textarea, td, th, a {{
  font-family: 'Nunito', 'Avenir Next', 'Segoe UI', sans-serif;
}}
.stApp {{ background: {BG}; }}
header[data-testid="stHeader"] {{ background: transparent; height: 2.6rem; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stMainMenu"], .stAppDeployButton,
#MainMenu, [data-testid="stStatusWidget"] {{ display: none !important; }}
.block-container {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1240px; }}
h1, h2, h3, h4 {{ color: {NAVY}; font-weight: 800; }}
p, li {{ color: #2B3550; }}

/* Barre latérale */
[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid {LINE}; }}
[data-testid="stSidebarHeader"] {{ padding: 1.4rem 1rem 1rem; border-bottom: 1px solid {LINE}; margin-bottom: .6rem; }}
[data-testid="stSidebarHeader"] img {{ height: 2.6rem !important; max-width: 100%; }}
[data-testid="stNavSectionHeader"] {{ color: #8A97B1; text-transform: uppercase; font-size: .72rem;
  letter-spacing: .08em; font-weight: 800; margin-top: .8rem; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 12px; padding: .6rem .85rem; margin: .18rem .2rem;
  border: 2px solid transparent; }}
[data-testid="stSidebarNavLink"] span {{ color: {NAVY}; font-weight: 600; font-size: 1rem; }}
[data-testid="stSidebarNavLink"]:hover {{ background: #F2F5FA; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: {GOLD}; border-color: {NAVY}; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ font-weight: 800; }}
[data-testid="stSidebarUserContent"] {{ padding-top: .4rem; }}
.n7-side-label {{ color: #8A97B1; text-transform: uppercase; font-size: .72rem; letter-spacing: .08em;
  font-weight: 800; margin: .4rem 0 .35rem; }}
.n7-side-card {{ background: {BG}; border: 1px solid {LINE}; border-radius: 14px; padding: .7rem .8rem;
  margin-bottom: .9rem; }}
.n7-side-card b {{ color: {NAVY}; display: block; line-height: 1.3; }}
.n7-side-card span {{ color: {MUTED}; font-size: .85rem; }}

/* Boutons : or pour l'action principale, contour marine pour le reste */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, .stLinkButton > a {{
  border-radius: 12px; font-weight: 700; padding: .55rem 1.15rem; transition: all .15s ease; min-height: 2.75rem; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
[class*="st-key-gold"] button {{ background: {GOLD} !important; border: 1.5px solid {GOLD} !important;
  color: {NAVY} !important; box-shadow: 0 2px 6px rgba(238, 180, 67, .35); }}
.stButton > button[kind="primary"]:hover, [class*="st-key-gold"] button:hover {{
  background: {GOLD_DARK} !important; border-color: {NAVY} !important; }}
.stButton > button[kind="primary"] p, [class*="st-key-gold"] button p {{ color: {NAVY}; font-weight: 800; }}
.stButton > button[kind="secondary"], .stDownloadButton > button {{
  background: #FFFFFF; border: 1.5px solid #D5DEEA; color: {NAVY}; }}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{
  border-color: {NAVY}; color: {NAVY}; background: #F7F9FC; }}
.stButton > button[kind="tertiary"] {{ color: {NAVY_SOFT}; font-weight: 700; padding: .2rem .4rem; min-height: 0; }}
[class*="st-key-card"] button, [class*="st-key-wide"] button {{ width: 100%; }}

/* Navigation entre sections (contrôle segmenté) */
[data-testid="stButtonGroup"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 16px;
  padding: .3rem; box-shadow: 0 1px 3px rgba(30, 43, 77, .05); }}
[data-testid="stBaseButton-segmented_control"], [data-testid="stBaseButton-segmented_controlActive"] {{
  border: none !important; border-radius: 12px !important; font-weight: 700; padding: .5rem 1rem;
  color: {MUTED}; background: transparent; }}
[data-testid="stBaseButton-segmented_controlActive"] {{ background: {NAVY} !important; color: #FFFFFF !important; }}
[data-testid="stBaseButton-segmented_controlActive"] p {{ color: #FFFFFF; }}

/* Champs */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {{
  border-radius: 12px !important; background: #FFFFFF; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: 18px; border: 2px dashed #C2CEE0; background: #FAFBFD;
  padding: 2.2rem 1.2rem; }}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: {GOLD}; background: #FFFBF2; }}

/* Cartes : les conteneurs nommés « panel-… » */
[class*="st-key-panel-"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 20px;
  padding: 1.2rem 1.4rem; box-shadow: 0 1px 3px rgba(30, 43, 77, .05); }}
[class*="st-key-panel-card"] {{ padding: 1.3rem 1.1rem 1.1rem; transition: box-shadow .15s ease, transform .15s ease; }}
[class*="st-key-panel-card"]:hover {{ box-shadow: 0 8px 22px rgba(30, 43, 77, .10); transform: translateY(-2px); }}

/* Indicateurs */
[data-testid="stMetric"] {{ background: {BG}; border-radius: 14px; padding: .8rem 1rem; }}
[data-testid="stMetricLabel"] p {{ color: {MUTED}; font-weight: 700; }}
[data-testid="stMetricValue"] {{ color: {NAVY}; font-weight: 800; }}
[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; }}
[data-testid="stExpander"] details {{ border-radius: 14px; border-color: {LINE}; background: #FFFFFF; }}

/* Assistant */
[data-testid="stChatMessage"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 18px;
  padding: 1rem 1.2rem; margin-bottom: .7rem; }}
[data-testid="stChatInput"] {{ border-radius: 16px; }}

/* Composants N7 */
.n7-title {{ font-size: 2rem !important; font-weight: 800; color: {NAVY}; margin: 0; line-height: 1.15; }}
.n7-sub {{ color: {MUTED}; font-size: 1.05rem !important; margin: .35rem 0 1.3rem; }}
.n7-eyebrow {{ color: {MUTED}; font-size: .78rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase;
  margin-bottom: .25rem; }}
.n7-h {{ font-size: 1.12rem; font-weight: 800; color: {NAVY}; margin: 0 0 .15rem; }}
.n7-hsub {{ color: {MUTED}; font-size: .9rem; margin: 0 0 .8rem; }}
.n7-muted {{ color: {MUTED}; font-size: .9rem; }}
.n7-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .9rem; margin: .2rem 0 1.3rem; }}
.n7-kpi {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 18px; padding: .95rem 1.1rem;
  border-left: 5px solid {NAVY}; }}
.n7-kpi .v {{ font-size: 1.85rem; font-weight: 800; color: {NAVY}; line-height: 1.1; }}
.n7-kpi .l {{ color: {MUTED}; font-weight: 700; font-size: .85rem; margin-top: .15rem; }}
.n7-kpi.go {{ border-left-color: {GREEN}; }} .n7-kpi.cond {{ border-left-color: {AMBER}; }}
.n7-kpi.nogo {{ border-left-color: {RED}; }} .n7-kpi.gold {{ border-left-color: {GOLD}; }}
.n7-tile {{ width: 76px; height: 76px; border-radius: 18px; color: #fff; font-weight: 800; font-size: 1.65rem;
  display: flex; align-items: center; justify-content: center; margin: .2rem auto .9rem;
  background: linear-gradient(135deg, {NAVY} 0%, {NAVY_SOFT} 55%, #8DB9DD 100%); }}
.n7-tile.small {{ width: 62px; height: 62px; font-size: 1.35rem; margin: 0; border-radius: 16px; }}
.n7-card-title {{ text-align: center; font-weight: 800; color: {NAVY}; font-size: 1.08rem; line-height: 1.3;
  min-height: 2.8rem; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
.n7-card-sub {{ text-align: center; color: {MUTED}; font-size: .86rem; min-height: 2.4rem; margin-top: .2rem;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
.n7-card-status {{ text-align: center; color: {MUTED}; font-size: .82rem; font-weight: 700; margin: .5rem 0 .2rem; }}
.n7-center {{ text-align: center; margin: .6rem 0 .1rem; min-height: 1.8rem; }}
.n7-pill {{ display: inline-block; padding: .22rem .75rem; border-radius: 999px; background: #EEF3FA;
  color: {NAVY}; font-weight: 700; font-size: .82rem; margin: .1rem .15rem; white-space: nowrap; }}
.n7-pill.go {{ background: #E3F4EA; color: {GREEN}; }}
.n7-pill.cond {{ background: #FDF1DC; color: {AMBER}; }}
.n7-pill.nogo {{ background: #FBE4E4; color: {RED}; }}
.n7-pill.gold {{ background: {GOLD}; color: {NAVY}; }}
.n7-hr {{ border: none; border-top: 1px solid {LINE}; margin: .8rem 0; }}
.n7-head {{ display: flex; gap: 1.1rem; align-items: center; }}
.n7-head h2 {{ margin: 0; font-size: 1.55rem; padding: 0; }}
.n7-head p {{ margin: .2rem 0 0; color: {MUTED}; }}
.n7-verdict {{ border-radius: 20px; padding: 1.3rem 1.5rem; color: #fff; }}
.n7-verdict .label {{ font-size: .8rem; text-transform: uppercase; letter-spacing: .08em; opacity: .85; font-weight: 700; }}
.n7-verdict .value {{ font-size: 2.1rem; font-weight: 800; line-height: 1.1; margin-top: .2rem; }}
.n7-verdict .score {{ float: right; font-size: 2.3rem; font-weight: 800; }}
.n7-verdict .blocking {{ margin-top: .6rem; font-size: .92rem; }}
.n7-axis h4 {{ margin: 0 0 .3rem; font-size: 1.02rem; padding: 0; }}
.n7-bar {{ height: 9px; background: #EEF1F6; border-radius: 99px; overflow: hidden; margin: .35rem 0 .7rem; }}
.n7-bar > span {{ display: block; height: 100%; border-radius: 99px; }}
.n7-factor {{ font-size: .9rem; color: #374151; margin: .2rem 0; }}
.n7-factor b {{ display: inline-block; min-width: 2.7rem; }}
.n7-sev {{ display: inline-block; padding: .12rem .55rem; border-radius: 8px; font-size: .72rem; font-weight: 800;
  color: #fff; text-transform: uppercase; margin-right: .5rem; }}
.n7-excerpt {{ border-left: 3px solid {GOLD}; background: #FAFBFD; padding: .5rem .8rem; border-radius: 0 10px 10px 0;
  color: #374151; font-size: .88rem; margin: .45rem 0; }}
.n7-excerpt .where {{ color: {MUTED}; font-size: .78rem; font-weight: 700; display: block; margin-bottom: .15rem; }}
.n7-hero {{ text-align: center; padding: 1.6rem 0 1rem; }}
.n7-hero h2 {{ font-size: 1.9rem; margin: .4rem 0 .3rem; }}
.n7-hero p {{ color: {MUTED}; }}

/* Parcours */
.n7-stepper {{ display: flex; align-items: center; gap: .4rem; margin: .9rem 0 1.1rem; flex-wrap: wrap; }}
.n7-step {{ display: flex; align-items: center; gap: .5rem; padding: .4rem .95rem .4rem .45rem; border-radius: 999px;
  background: #FFFFFF; border: 1px solid {LINE}; color: {MUTED}; font-weight: 700; font-size: .9rem; }}
.n7-step b {{ display: inline-flex; width: 1.6rem; height: 1.6rem; border-radius: 50%; align-items: center;
  justify-content: center; background: #EEF1F6; color: {MUTED}; font-size: .8rem; }}
.n7-step.done {{ color: {NAVY}; }} .n7-step.done b {{ background: {NAVY}; color: #fff; }}
.n7-step.current {{ background: {GOLD}; border: 2px solid {NAVY}; color: {NAVY}; }}
.n7-step.current b {{ background: {NAVY}; color: #fff; }}
.n7-step-sep {{ width: 1.4rem; height: 2px; background: #D5DEEA; border-radius: 2px; }}
.n7-guide {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; }}
.n7-guide > div {{ display: flex; gap: .8rem; align-items: flex-start; }}
.n7-guide .num {{ flex: none; width: 2.2rem; height: 2.2rem; border-radius: 12px; background: {GOLD}; color: {NAVY};
  font-weight: 800; display: flex; align-items: center; justify-content: center; }}
.n7-guide h4 {{ margin: 0 0 .15rem; font-size: 1rem; padding: 0; }}
.n7-guide p {{ margin: 0; color: {MUTED}; font-size: .88rem; }}
.n7-progress {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: .15rem 1.2rem; }}
.n7-progress div {{ padding: .3rem 0; color: #9AA6BF; font-weight: 600; }}
.n7-progress .done {{ color: {GREEN}; }} .n7-progress .current {{ color: {NAVY}; font-weight: 800; }}

/* Devis */
.n7-gantt {{ overflow-x: auto; }}
.n7-gantt table {{ border-collapse: separate; border-spacing: 3px; width: 100%; }}
.n7-gantt th {{ font-size: .75rem; color: {MUTED}; font-weight: 700; text-align: center; border: none; padding: 0; }}
.n7-gantt th.lbl {{ text-align: left; color: {NAVY}; font-size: .85rem; white-space: nowrap; padding-right: .8rem; }}
.n7-gantt td {{ height: 1.35rem; min-width: 1.3rem; background: #EEF1F6; border-radius: 5px; border: none; padding: 0; }}
.n7-gantt td.on {{ background: {NAVY}; }} .n7-gantt td.on.milestone {{ background: {GOLD}; }}
.n7-item {{ padding: .55rem 0 .35rem; border-top: 1px solid {LINE}; }}
.n7-item:first-of-type {{ border-top: none; }}
.n7-item b {{ color: {NAVY}; }}
.n7-item ul {{ margin: .35rem 0 0 1.1rem; padding: 0; }} .n7-item li {{ margin: .12rem 0; color: #2B3550; }}
</style>
"""


# ------------------------------------------------------------------ conteneurs


def panel(key: str) -> DeltaGenerator:
    """Carte blanche arrondie (stylée par la clé « panel-… »)."""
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


def tile(name: str, small: bool = False) -> str:
    return f'<div class="n7-tile{" small" if small else ""}">{escape(initials(name))}</div>'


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
        f'<div class="n7-verdict" style="background:{color}"><span class="score">{decision["overall"]}/100</span>'
        f'<div class="label">Recommandation</div><div class="value">{escape(label)}</div>{blocking}</div>'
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
        f'<div class="n7-axis"><h4>{escape(axis["name"])} · {score}/100</h4>'
        f'<div class="n7-bar"><span style="width:{score}%;background:{_bar_color(score)}"></span></div>'
        f"{factors}</div>"
    )


def severity(level: str) -> str:
    return f'<span class="n7-sev" style="background:{SEVERITY_COLORS.get(level, NAVY)}">{escape(level)}</span>'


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
        f'<div><span class="num">{i}</span><span><h4>{escape(title)}</h4><p>{escape(text)}</p></span></div>'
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
            rows.append(f'<div class="current">● {escape(label)}…</div>')
        else:
            rows.append(f"<div>○ {escape(label)}</div>")
    return f'<div class="n7-progress">{"".join(rows)}</div>'


def gantt(rows: list[dict[str, Any]], weeks: int) -> str:
    """Calendrier prévisionnel : une ligne par phase, kick-off et closing en or."""
    head = "".join(f"<th>{w}</th>" for w in range(1, weeks + 1))
    body = []
    for row in rows:
        cells = "".join(
            f'<td class="{"on " + row["kind"] if w in row["weeks"] else ""}"></td>' for w in range(1, weeks + 1)
        )
        body.append(f'<tr><th class="lbl">{escape(row["label"])}</th>{cells}</tr>')
    return (
        f'<div class="n7-gantt"><table><thead><tr><th class="lbl">Semaines</th>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )


def quote_item(item: dict[str, Any]) -> str:
    points = "".join(f"<li>{escape(p)}</li>" for p in item["points"])
    listing = f"<ul>{points}</ul>" if points else ""
    jeh = pill(f"{item['jeh']} JEH", "gold")
    return (
        f'<div class="n7-item"><b>Item {escape(item["code"])} (SP{item["sp"]}) · {escape(item["title"])}</b> '
        f'{pill(item["weeks_label"])}{jeh}{listing}</div>'
    )
