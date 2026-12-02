"""Charte N7 Consulting (bleu marine, or, fond bleuté) et composants HTML de l'interface."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).parent / "assets"
LOGO = str(ASSETS / "n7_logo.svg")
ICON = str(ASSETS / "n7_icon.svg")

NAVY = "#1E2B4D"
NAVY_SOFT = "#3B5B86"
GOLD = "#EEB443"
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

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap');
html, body, .stApp, h1, h2, h3, h4, h5, h6, p, li, label, button, input, textarea, td, th, a {{
  font-family: 'Nunito', 'Avenir Next', 'Segoe UI', sans-serif;
}}
.stApp {{ background: {BG}; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 2.4rem; max-width: 1320px; }}
h1, h2, h3, h4 {{ color: {NAVY}; font-weight: 800; }}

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

/* Boutons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  border-radius: 12px; font-weight: 700; padding: .55rem 1.15rem; transition: all .15s ease; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
  background: {NAVY}; border: 1px solid {NAVY}; color: #fff; }}
.stButton > button[kind="primary"]:hover {{ background: #26375F; border-color: #26375F; }}
.stButton > button[kind="secondary"], .stDownloadButton > button {{
  background: #F7F9FC; border: 1.5px solid #D5DEEA; color: {NAVY}; }}
.stButton > button[kind="secondary"]:hover {{ border-color: {NAVY}; color: {NAVY}; }}
[class*="st-key-card"] button, [class*="st-key-card"] .stButton {{ width: 100%; }}
[class*="st-key-gold"] button {{ background: {GOLD} !important; border: 1px solid {GOLD} !important;
  color: {NAVY} !important; }}
[class*="st-key-gold"] button:hover {{ background: #E5A82E !important; }}

/* Champs */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {{
  border-radius: 12px !important; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: 16px; border: 2px dashed #C9D4E3; background: #FAFBFD; }}

/* Cartes (conteneurs à bordure) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
  background: #FFFFFF; border-radius: 20px; border: 1px solid {LINE};
  box-shadow: 0 1px 3px rgba(30, 43, 77, .05); }}

/* Onglets */
.stTabs [data-baseweb="tab-list"] {{ gap: .4rem; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 700; color: {MUTED}; padding: .6rem .9rem; }}
.stTabs [aria-selected="true"] {{ color: {NAVY}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {GOLD}; height: 3px; }}

/* Indicateurs */
[data-testid="stMetric"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 16px; padding: .9rem 1rem; }}
[data-testid="stMetricLabel"] p {{ color: {MUTED}; font-weight: 700; }}
[data-testid="stMetricValue"] {{ color: {NAVY}; font-weight: 800; }}

/* Assistant */
[data-testid="stChatMessage"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 18px;
  padding: 1rem 1.2rem; margin-bottom: .7rem; }}
[data-testid="stChatInput"] {{ border-radius: 16px; }}

/* Composants N7 */
.n7-title {{ font-size: 2.3rem !important; font-weight: 800; color: {NAVY}; margin: 0; line-height: 1.15; }}
.n7-sub {{ color: {MUTED}; font-size: 1.08rem !important; margin: .35rem 0 1.4rem; }}
.n7-count {{ color: {MUTED}; margin: .2rem 0 .8rem; }} .n7-count b {{ color: {NAVY}; }}
.n7-tile {{ width: 84px; height: 84px; border-radius: 18px; color: #fff; font-weight: 800; font-size: 1.8rem;
  display: flex; align-items: center; justify-content: center; margin: .4rem auto 1rem;
  background: linear-gradient(135deg, {NAVY} 0%, {NAVY_SOFT} 55%, #8DB9DD 100%); }}
.n7-tile.small {{ width: 64px; height: 64px; font-size: 1.4rem; margin: 0; border-radius: 16px; }}
.n7-card-title {{ text-align: center; font-weight: 800; color: {NAVY}; font-size: 1.15rem; line-height: 1.3;
  min-height: 3rem; }}
.n7-card-sub {{ text-align: center; color: {MUTED}; font-size: .88rem; min-height: 2.4rem; margin-top: .2rem; }}
.n7-center {{ text-align: center; margin: .5rem 0 .2rem; }}
.n7-pill {{ display: inline-block; padding: .22rem .75rem; border-radius: 999px; background: #EEF3FA;
  color: {NAVY}; font-weight: 700; font-size: .82rem; margin: .1rem .15rem; }}
.n7-pill.go {{ background: #E3F4EA; color: {GREEN}; }}
.n7-pill.cond {{ background: #FDF1DC; color: {AMBER}; }}
.n7-pill.nogo {{ background: #FBE4E4; color: {RED}; }}
.n7-pill.gold {{ background: {GOLD}; color: {NAVY}; }}
.n7-hr {{ border: none; border-top: 1px solid {LINE}; margin: 1rem 0; }}
.n7-head {{ display: flex; gap: 1.1rem; align-items: center; }}
.n7-head h2 {{ margin: 0; font-size: 1.6rem; }}
.n7-head p {{ margin: .2rem 0 0; color: {MUTED}; }}
.n7-verdict {{ border-radius: 20px; padding: 1.3rem 1.5rem; color: #fff; }}
.n7-verdict .label {{ font-size: .8rem; text-transform: uppercase; letter-spacing: .08em; opacity: .85; font-weight: 700; }}
.n7-verdict .value {{ font-size: 2.1rem; font-weight: 800; line-height: 1.1; margin-top: .2rem; }}
.n7-verdict .score {{ float: right; font-size: 2.3rem; font-weight: 800; }}
.n7-verdict .blocking {{ margin-top: .6rem; font-size: .92rem; }}
.n7-axis h4 {{ margin: 0 0 .3rem; font-size: 1.02rem; }}
.n7-bar {{ height: 9px; background: #EEF1F6; border-radius: 99px; overflow: hidden; margin: .35rem 0 .7rem; }}
.n7-bar > span {{ display: block; height: 100%; border-radius: 99px; }}
.n7-factor {{ font-size: .9rem; color: #374151; margin: .2rem 0; }}
.n7-factor b {{ display: inline-block; min-width: 2.7rem; }}
.n7-sev {{ display: inline-block; padding: .12rem .55rem; border-radius: 8px; font-size: .72rem; font-weight: 800;
  color: #fff; text-transform: uppercase; margin-right: .5rem; }}
.n7-excerpt {{ border-left: 3px solid {GOLD}; background: #FAFBFD; padding: .5rem .8rem; border-radius: 0 10px 10px 0;
  color: #374151; font-size: .88rem; margin: .45rem 0; }}
.n7-excerpt .where {{ color: {MUTED}; font-size: .78rem; font-weight: 700; display: block; margin-bottom: .15rem; }}
.n7-hero {{ text-align: center; padding: 2.2rem 0 1.2rem; }}
.n7-hero img {{ width: 64px; }}
.n7-hero h2 {{ font-size: 1.9rem; margin: .8rem 0 .3rem; }}
.n7-hero p {{ color: {MUTED}; }}
.n7-badge {{ font-size: .8rem; font-weight: 700; color: {MUTED}; margin-top: .4rem; }}
</style>
"""


def initials(name: str) -> str:
    words = [w for w in re.split(r"[\s\-_'’]+", name) if w and w[0].isalnum()]
    if not words:
        return "AO"
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()


def page_title(title: str, subtitle: str) -> str:
    return f'<div class="n7-title">{escape(title)}</div><div class="n7-sub">{escape(subtitle)}</div>'


def tile(name: str, small: bool = False) -> str:
    return f'<div class="n7-tile{" small" if small else ""}">{escape(initials(name))}</div>'


def pill(text: str, kind: str = "") -> str:
    return f'<span class="n7-pill {kind}">{escape(text)}</span>'


def verdict_pill(verdict: str | None) -> str:
    if not verdict:
        return pill("Non analysé")
    kind, _, label = VERDICT_STYLE.get(verdict, ("", NAVY, verdict))
    return pill(label, kind)


def deadline_pill(days_left: int | None) -> str:
    if days_left is None:
        return ""
    if days_left < 0:
        return pill("Clos", "nogo")
    return pill(f"J-{days_left}", "gold" if days_left <= 7 else "")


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
