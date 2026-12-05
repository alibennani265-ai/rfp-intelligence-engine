"""Charte N7 Consulting et composants HTML de l'interface.

Tout part du logo : le bleu abysse de son fond porte la barre latérale et le bandeau de chaque
page, et son faisceau doré y revient comme seul ornement. Le reste est calme : fond porcelaine,
blocs blancs à filet fin, titres en Cormorant (le classicisme du logotype), texte en Hanken
Grotesk. L'or ne marque que l'action principale et l'élément actif.
"""

from __future__ import annotations

import base64
import re
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any

import streamlit as st

if TYPE_CHECKING:
    from streamlit.delta_generator import DeltaGenerator

ASSETS = Path(__file__).parent / "assets"
LOGO = str(ASSETS / "n7_logo.png")
ICON = str(ASSETS / "n7_icon.png")
STRANDS = "data:image/png;base64," + base64.b64encode((ASSETS / "n7_strands.png").read_bytes()).decode()

ABYSS = "#12304D"  # fond du logo
NAVY = "#1B2A44"  # texte
GOLD = "#F5B321"  # or du logo
GOLD_PALE = "#F8D58A"
GOLD_TEXT = "#B57A06"  # or lisible sur blanc
PORCELAIN = "#F3F5F8"
LINE = "#DCE1E8"
MUTED = "#6B778C"
ON_ABYSS = "#AFC0D8"  # texte secondaire sur le bandeau
GREEN, AMBER, RED = "#2E7D5B", "#B7791F", "#B83A3A"
AVATAR_TONES = (
    ("#E2EFE8", "#2E6B50"), ("#FBEFD2", "#8E6206"), ("#E3E9F4", "#2C4C80"),
    ("#EFE6F2", "#6E3F82"), ("#E1EDF3", "#2A6680"),
)
VERDICT_STYLE = {
    "GO": ("go", GREEN, "GO"),
    "GO sous conditions": ("cond", AMBER, "GO sous conditions"),
    "NO-GO": ("nogo", RED, "NO-GO"),
}
SEVERITY_COLORS = {"bloquant": RED, "majeur": AMBER, "mineur": "#55627A"}

JOURNEY = ("Importer", "Analyser", "Décider", "Préparer la réponse")
ANALYSIS_STEPS = (
    "Identité du marché", "Dates clés", "Critères de jugement", "Exécution", "Prix et paiement",
    "Pièces à fournir", "Risques CNJE et juridiques", "Chiffrage et équipe", "Méthodologie", "Synthèse",
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Hanken+Grotesk:wght@400;500;600;700&display=swap');
html, body, .stApp, p, li, label, button, input, textarea, td, th, a, span, div {{
  font-family: 'Hanken Grotesk', 'Helvetica Neue', Arial, sans-serif;
}}
.stApp {{ background: {PORCELAIN}; color: {NAVY}; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stMainMenu"], .stAppDeployButton,
#MainMenu, [data-testid="stStatusWidget"] {{ display: none !important; }}
.block-container {{ padding: 0 3rem 4rem; max-width: none; }}
h1, h2, h3, h4 {{ color: {NAVY}; font-weight: 600; }}
p, li {{ color: {NAVY}; }}
.n7-num, .n7-kpi .v, .n7-figure b, .n7-verdict .score, .n7-band h1 {{ font-variant-numeric: lining-nums tabular-nums; }}

.n7-band h1 *, .n7-head h2 *, .n7-hero h2 *, .n7-guide h4 * {{
  font-family: 'Cormorant Garamond', Georgia, serif !important; font-variant-numeric: lining-nums; }}

/* Barre latérale : le fond du logo */
[data-testid="stSidebar"] {{ background: {ABYSS}; border-right: none; }}
[data-testid="stSidebarHeader"] {{ padding: 1.4rem 1.2rem .4rem; height: auto; }}
[data-testid="stSidebarHeader"] [data-testid="stLogo"], [data-testid="stSidebarHeader"] img {{
  height: auto !important; width: 190px !important; max-width: 100%; max-height: none !important; }}
[data-testid="stSidebar"] p, [data-testid="stSidebar"] li {{ color: inherit; }}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * {{ color: #C9A04A !important; font-size: .82rem;
  font-weight: 600; text-transform: none; letter-spacing: 0; }}
[data-testid="stNavSectionHeader"] {{ margin: 1.1rem 0 .2rem; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 0; padding: .55rem 1rem; margin: 0; border-left: 2px solid transparent; }}
[data-testid="stSidebarNavLink"], [data-testid="stSidebarNavLink"] span, [data-testid="stSidebarNavLink"] p {{
  color: {GOLD_PALE} !important; font-weight: 500; font-size: .98rem; }}
[data-testid="stSidebarNavLink"]:hover {{ background: rgba(255, 255, 255, .04); }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: rgba(245, 179, 33, .08); border-left-color: {GOLD}; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span, [data-testid="stSidebarNavLink"][aria-current="page"] p {{
  color: {GOLD} !important; font-weight: 700; }}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{ color: #C9A04A !important; }}
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {{ color: {GOLD} !important; }}
[data-testid="stSidebarNavSeparator"] {{ border-color: #24486F; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ color: #7F95B5; }}
.n7-side-label {{ color: #C9A04A; font-size: .82rem; font-weight: 600; margin: 1rem 0 .35rem; }}
.n7-side-card {{ border-left: 2px solid {GOLD}; padding: .15rem 0 .15rem .8rem; margin: .4rem 0 .6rem; }}
.n7-side-card b {{ color: #FFFFFF; display: block; line-height: 1.35; font-weight: 600; }}
.n7-side-card span {{ color: #9FB2CC; font-size: .86rem; }}

/* Bandeau de page : bleu abysse et faisceau doré du logo */
.n7-band {{ position: relative; margin: 0 -3rem 0; padding: 1.6rem 3rem 2.1rem; background-color: {ABYSS};
  background-image: url({STRANDS}); background-repeat: no-repeat; background-position: right 7% center;
  background-size: auto 150%; color: #FFFFFF; overflow: hidden; }}
.n7-band .crumbs {{ color: {ON_ABYSS}; font-size: .9rem; margin-bottom: 1.4rem; }}
.n7-band .crumbs b {{ color: #FFFFFF; font-weight: 500; }}
.n7-band .crumbs .sep {{ margin: 0 .55rem; color: #5D7699; }}
.n7-band h1 {{ font-family: 'Cormorant Garamond', Georgia, serif !important; color: #FFFFFF; font-weight: 600;
  font-size: 3.1rem; line-height: 1.05; margin: 0; padding: 0; max-width: 62%; letter-spacing: -.01em; }}
.n7-band .lead {{ color: {ON_ABYSS}; font-size: 1.05rem; margin: .55rem 0 0; max-width: 60%; line-height: 1.5; }}
.n7-band .meta {{ margin-top: 1rem; display: flex; flex-wrap: wrap; gap: .4rem; }}
.n7-band .n7-pill {{ background: rgba(255, 255, 255, .08); color: #E3EAF4; }}
.n7-band .n7-pill.go {{ background: rgba(46, 125, 91, .28); color: #BDE5D2; }}
.n7-band .n7-pill.cond {{ background: rgba(245, 179, 33, .18); color: {GOLD_PALE}; }}
.n7-band .n7-pill.nogo {{ background: rgba(184, 58, 58, .3); color: #F3C3C3; }}
.n7-band .n7-pill.gold {{ background: {GOLD}; color: {ABYSS}; }}
.n7-figures {{ display: flex; flex-wrap: wrap; gap: 0; margin-top: 1.8rem; max-width: 70%; }}
.n7-figure {{ padding: 0 2.2rem 0 0; margin-right: 2.2rem; border-right: 1px solid #2A4B72; }}
.n7-figure:last-child {{ border-right: none; }}
.n7-figure b {{ display: block; font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 2.5rem;
  font-weight: 600; line-height: 1; color: #FFFFFF; }}
.n7-figure span {{ color: {ON_ABYSS}; font-size: .88rem; }}
.n7-figure.gold b {{ color: {GOLD}; }}
/* Fil du parcours : l'or avance jusqu'à l'étape en cours */
.n7-thread {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .5rem; margin-top: 1.8rem;
  max-width: 64%; }}
.n7-thread .n7-step {{ border-top: 2px solid #2A4B72; padding-top: .55rem; color: #7F95B5; font-size: .88rem; }}
.n7-thread .n7-step.done {{ border-top-color: {GOLD}; color: {ON_ABYSS}; }}
.n7-thread .n7-step.current {{ border-top-color: {GOLD}; color: #FFFFFF; font-weight: 600; }}
/* Commandes posées sur le bandeau, en haut à droite */
div:has(> [class*="st-key-bandactions"]) {{ height: 0 !important; min-height: 0 !important; margin-bottom: -1rem;
  overflow: visible; position: relative; z-index: 5; }}
[class*="st-key-bandactions"] {{ position: relative; z-index: 5; height: 0 !important; min-height: 0; overflow: visible;
  top: 1.2rem; }}
[class*="st-key-bandactions"] [data-testid="stHorizontalBlock"] {{ justify-content: flex-end; }}
[class*="st-key-bandactions"] .stButton > button[kind="secondary"] {{ background: transparent;
  border-color: #3A5F8A; color: #FFFFFF; }}
[class*="st-key-bandactions"] .stButton > button[kind="secondary"]:hover {{ border-color: {GOLD}; color: {GOLD}; }}
[class*="st-key-bandactions"] .stButton > button[kind="secondary"] p {{ color: inherit; }}
[class*="st-key-bandactions"] [data-baseweb="select"] > div {{ background: #1B3D60; border-color: #3A5F8A;
  color: #FFFFFF; }}
[class*="st-key-bandactions"] [data-baseweb="select"] * {{ color: #FFFFFF; }}
.n7-under {{ height: 1.8rem; }}

/* Boutons : l'or pour l'action principale, angles nets */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  border-radius: 2px; font-weight: 600; padding: .55rem 1.2rem; min-height: 2.6rem; box-shadow: none;
  transition: background-color .12s ease, border-color .12s ease, color .12s ease; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
  background: {GOLD} !important; border: 1px solid {GOLD} !important; color: {ABYSS} !important; }}
.stButton > button[kind="primary"]:hover {{ background: #E5A30F !important; border-color: #E5A30F !important; }}
.stButton > button[kind="primary"] p {{ color: {ABYSS}; font-weight: 600; }}
.stButton > button[kind="secondary"], .stDownloadButton > button {{ background: #FFFFFF; border: 1px solid {LINE};
  color: {NAVY}; }}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{ border-color: {NAVY}; color: {NAVY}; }}
.stButton > button[kind="tertiary"] {{ color: {NAVY}; font-weight: 600; padding: .2rem 0; min-height: 0;
  text-decoration: underline; text-decoration-color: {LINE}; text-underline-offset: .3em; }}
.stButton > button[kind="tertiary"]:hover {{ color: {GOLD_TEXT}; text-decoration-color: {GOLD}; }}
.stButton > button:focus-visible {{ outline: 2px solid {GOLD}; outline-offset: 2px; }}
[class*="st-key-wide"] button, [class*="st-key-card-sugg"] button, [class*="st-key-card-edit"] button {{ width: 100%; }}
[class*="st-key-card-sugg"] button, [class*="st-key-card-edit"] button {{ justify-content: flex-start; text-align: left;
  min-height: 3.4rem; font-weight: 500; height: 100%; }}
[class*="st-key-card-sugg"] button p, [class*="st-key-card-edit"] button p {{ white-space: normal; overflow: visible;
  text-overflow: clip; }}

/* Onglets du dossier : texte, souligné d'or */
.st-key-section {{ background: #FFFFFF; border-bottom: 1px solid {LINE}; margin: 0 -3rem; padding: 0 3rem;
  width: calc(100% + 6rem) !important; max-width: none !important; }}
[data-testid="stButtonGroup"]:has(button[data-variant="segmented_control"]) {{ background: transparent; border: none;
  border-radius: 0; padding: 0; box-shadow: none; }}
[data-testid="stButtonGroup"]:has(button[data-variant="segmented_control"]) > div {{ gap: 2.4rem; flex-wrap: wrap; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] {{
  border: none !important; border-radius: 0 !important; font-weight: 500; padding: 1rem .05rem .85rem !important;
  color: {MUTED}; background: transparent !important; box-shadow: none !important; margin-bottom: -1px;
  border-bottom: 2px solid transparent !important; min-height: 0; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:hover {{ color: {NAVY}; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] {{
  border-bottom-color: {GOLD} !important; }}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] p {{
  color: {NAVY}; font-weight: 700; }}
/* Filtres */
[data-testid="stButtonGroup"] button[data-variant="pills"] {{ border: 1px solid transparent !important;
  border-radius: 2px !important; background: transparent; color: {MUTED}; font-weight: 500; padding: .4rem .85rem;
  box-shadow: none; }}
[data-testid="stButtonGroup"] button[data-variant="pills"][aria-checked="true"] {{ background: #FFFFFF !important;
  border-color: {LINE} !important; }}
[data-testid="stButtonGroup"] button[data-variant="pills"][aria-checked="true"] p {{ color: {NAVY}; font-weight: 600; }}

/* Champs */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {{ border-radius: 2px !important; }}
[data-testid="stWidgetLabel"] p {{ color: {NAVY}; font-weight: 600; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: 2px; border: 1px dashed #AEB8C7; background: #FFFFFF;
  padding: 2.6rem 1.2rem; }}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: {GOLD}; }}

/* Blocs */
[class*="st-key-panel-"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 2px; padding: 1.4rem 1.6rem; }}
[data-testid="stDataFrame"] {{ border: 1px solid {LINE}; }}
[data-testid="stExpander"] details {{ border-radius: 2px; border-color: {LINE}; background: #FFFFFF; }}
[data-testid="stExpander"] summary p {{ color: {NAVY}; font-weight: 600; }}
[data-testid="stAlert"] {{ border-radius: 2px; }}

/* Assistant */
[data-testid="stChatMessage"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 2px;
  padding: 1.1rem 1.3rem; margin-bottom: .7rem; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{ background: transparent;
  border-color: transparent; border-left: 2px solid {GOLD}; }}
[data-testid="stChatInput"], [data-testid="stChatInput"] > div {{ border-radius: 2px; }}

/* Titres de blocs et textes */
.n7-title {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 2.6rem !important; font-weight: 600;
  color: {NAVY}; margin: 0; line-height: 1.1; }}
.n7-sub {{ color: {MUTED}; font-size: 1rem !important; margin: .4rem 0 1.4rem; }}
.n7-eyebrow {{ color: {MUTED}; font-size: .88rem; font-weight: 500; margin-bottom: .2rem; }}
.n7-h {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 1.5rem !important; font-weight: 600;
  color: {NAVY}; margin: 0 !important; line-height: 1.2; font-variant-numeric: lining-nums; }}
.n7-hsub {{ color: {MUTED}; font-size: .92rem !important; margin: .2rem 0 1rem !important; }}
.n7-muted {{ color: {MUTED}; font-size: .92rem; }}
.n7-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); background: #FFFFFF;
  border: 1px solid {LINE}; margin: 0 0 1.6rem; }}
.n7-kpi {{ padding: 1.1rem 1.4rem; border-left: 1px solid {LINE}; }}
.n7-kpi:first-child {{ border-left: none; }}
.n7-kpi .v {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 2.1rem; font-weight: 600;
  color: {NAVY}; line-height: 1.05; }}
.n7-kpi .l {{ color: {MUTED}; font-size: .86rem; margin-top: .3rem; }}
.n7-kpi.gold {{ box-shadow: inset 0 3px 0 {GOLD}; }}
.n7-kpi.go .v {{ color: {GREEN}; }} .n7-kpi.cond .v {{ color: {AMBER}; }} .n7-kpi.nogo .v {{ color: {RED}; }}
.n7-avatar {{ display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; flex: none;
  font-weight: 600; }}
.n7-pill {{ display: inline-block; padding: .16rem .55rem; border-radius: 2px; background: #EDF0F4; color: {NAVY};
  font-weight: 500; font-size: .82rem; margin: 0 .3rem .1rem 0; white-space: nowrap; }}
.n7-pill.go {{ background: #E2EFE8; color: {GREEN}; }}
.n7-pill.cond {{ background: #FBEFD2; color: #8E6206; }}
.n7-pill.nogo {{ background: #F6E1E1; color: {RED}; }}
.n7-pill.gold {{ background: {GOLD}; color: {ABYSS}; }}
.n7-hr {{ border: none; border-top: 1px solid {LINE}; margin: .8rem 0; }}
.n7-head {{ display: flex; gap: 1rem; align-items: center; }}
.n7-head h2 {{ font-family: 'Cormorant Garamond', Georgia, serif !important; margin: 0; font-size: 1.9rem;
  font-weight: 600; padding: 0; line-height: 1.15; }}
.n7-head p {{ margin: .25rem 0 0; color: {MUTED}; }}
.n7-verdict {{ background: #FFFFFF; border: 1px solid {LINE}; border-top: 3px solid; padding: 1.4rem 1.6rem; }}
.n7-verdict .label {{ font-size: .9rem; color: {MUTED}; }}
.n7-verdict .top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: .2rem 1rem; }}
.n7-verdict .value {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 2.6rem; font-weight: 600;
  line-height: 1.05; margin-top: .3rem; }}
.n7-verdict .score {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 1.7rem; font-weight: 600;
  color: {NAVY}; white-space: nowrap; }}
.n7-verdict .blocking {{ margin-top: .8rem; font-size: .92rem; color: {RED}; }}
.n7-axis .head {{ font-variant-numeric: lining-nums; display: flex; justify-content: space-between; align-items: baseline; margin: 0 0 .6rem; padding: 0;
  font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 1.35rem; font-weight: 600; color: {NAVY}; }}
.n7-axis .head span {{ font-family: 'Hanken Grotesk', sans-serif !important; font-size: .95rem; color: {MUTED}; font-weight: 500; }}
.n7-bar {{ height: 3px; background: #E8ECF1; margin: 0 0 .8rem; }}
.n7-bar > span {{ display: block; height: 100%; }}
.n7-factor {{ display: flex; gap: .9rem; font-size: .92rem; color: {NAVY}; padding: .38rem 0; border-top: 1px solid #EEF1F4; }}
.n7-factor b {{ flex: none; min-width: 2.4rem; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }}
.n7-sev {{ display: inline-block; padding: .08rem .45rem; border-radius: 2px; font-size: .76rem; font-weight: 600;
  margin-right: .6rem; border: 1px solid currentColor; }}
.n7-excerpt {{ border-left: 2px solid {GOLD}; padding: .35rem .95rem; color: {NAVY}; font-size: .9rem; margin: .55rem 0; }}
.n7-excerpt .where {{ color: {MUTED}; font-size: .8rem; display: block; margin-bottom: .15rem; }}
.n7-hero {{ padding: .2rem 0 1.4rem; }}
.n7-hero h2 {{ font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 2.2rem; font-weight: 600;
  margin: 0 0 .3rem; }}
.n7-hero p {{ color: {MUTED}; }}

/* Tableau des dossiers */
.n7-th {{ color: {MUTED}; font-size: .85rem; font-weight: 500; padding: .2rem 0 .65rem; }}
[class*="st-key-row-"] {{ border-top: 1px solid {LINE}; padding: .7rem 0; background: transparent; }}
[class*="st-key-row-"]:hover {{ background: #FFFFFF; }}
.n7-cell-name {{ display: flex; align-items: center; gap: .9rem; }}
.n7-cell-name b {{ color: {NAVY}; font-weight: 600; display: block; line-height: 1.3; font-size: 1.02rem; }}
.n7-cell-name small {{ color: {MUTED}; font-size: .88rem; display: -webkit-box; -webkit-line-clamp: 1;
  -webkit-box-orient: vertical; overflow: hidden; }}
.n7-cell {{ color: {NAVY}; font-size: .98rem; font-variant-numeric: tabular-nums; }}
.n7-cell.muted {{ color: {MUTED}; }}

/* Mode d'emploi et progression */
.n7-guide {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1.6rem; }}
.n7-guide > div {{ border-top: 2px solid {GOLD}; padding-top: .9rem; }}
.n7-guide .num {{ color: {GOLD_TEXT}; font-weight: 600; font-size: .88rem; }}
.n7-guide h4 {{ font-family: 'Cormorant Garamond', Georgia, serif !important; margin: .2rem 0 .3rem; font-size: 1.4rem;
  padding: 0; }}
.n7-guide p {{ margin: 0; color: {MUTED}; font-size: .92rem; }}
.n7-progress {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 0 1.8rem; }}
.n7-progress div {{ padding: .45rem 0; color: #A3ADBD; border-bottom: 1px solid #EEF1F4; }}
.n7-progress .done {{ color: {NAVY}; }}
.n7-progress .current {{ color: {NAVY}; font-weight: 700; box-shadow: inset 2px 0 0 {GOLD}; padding-left: .7rem; }}

/* Méthodologie */
.n7-item {{ padding: .85rem 0 .55rem; border-top: 1px solid #EEF1F4; }}
.n7-item:first-of-type {{ border-top: none; padding-top: .2rem; }}
.n7-item b {{ color: {NAVY}; font-weight: 600; }}
.n7-item ul {{ margin: .45rem 0 0 1.1rem; padding: 0; }} .n7-item li {{ margin: .18rem 0; color: {NAVY}; line-height: 1.5; }}

@media (max-width: 900px) {{
  .block-container {{ padding: 0 1.2rem 3rem; }}
  .n7-band {{ margin: 0 -1.2rem; padding: 1.4rem 1.2rem 1.8rem; background-size: auto 110%; background-position: right -40px center; }}
  .n7-band h1, .n7-band .lead, .n7-figures, .n7-thread {{ max-width: 100%; }}
  .n7-band h1 {{ font-size: 2.3rem; }}
  .st-key-section {{ margin: 0 -1.2rem; padding: 0 1.2rem; width: calc(100% + 2.4rem) !important; }}
  [data-testid="stButtonGroup"]:has(button[data-variant="segmented_control"]) > div {{ gap: 1.2rem; }}
  [class*="st-key-bandactions"] {{ position: static; height: auto; top: 0; }}
}}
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


def band_actions() -> DeltaGenerator:
    """Commandes (boutons, sélecteurs) posées en haut à droite du bandeau qui suit."""
    return st.container(key="bandactions")


def masthead(
    title: str,
    lead: str = "",
    *,
    crumbs: tuple[str, ...] = (),
    meta: str = "",
    figures: list[tuple[str, str, str]] | None = None,
    thread: int | None = None,
) -> None:
    """Bandeau de page, bleu abysse et faisceau doré : fil d'Ariane, titre, chapeau, puis au choix
    des étiquettes, des chiffres clés (valeur, libellé, teinte) ou le fil du parcours."""
    parts = [escape(c) for c in crumbs]
    trail = '<span class="sep">/</span>'.join([*parts[:-1], f"<b>{parts[-1]}</b>"]) if parts else "&nbsp;"
    body = [f'<div class="crumbs">{trail}</div>', f"<h1>{escape(title)}</h1>"]
    if lead:
        body.append(f'<p class="lead">{escape(lead)}</p>')
    if meta:
        body.append(f'<div class="meta">{meta}</div>')
    if figures:
        cells = "".join(
            f'<div class="n7-figure {tone}"><b>{escape(value)}</b><span>{escape(label)}</span></div>'
            for value, label, tone in figures
        )
        body.append(f'<div class="n7-figures">{cells}</div>')
    if thread is not None:
        body.append(stepper(thread))
    html(f'<div class="n7-band">{"".join(body)}</div>')


def topbar(*crumbs: str) -> None:
    """Fil d'Ariane seul (pages sans bandeau complet)."""
    masthead(crumbs[-1] if crumbs else "", crumbs=crumbs)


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
        f'<div class="n7-axis"><div class="head">{escape(axis["name"])}<span>{score}/100</span></div>'
        f'<div class="n7-bar"><span style="width:{score}%;background:{_bar_color(score)}"></span></div>'
        f"{factors}</div>"
    )


def severity(level: str) -> str:
    return f'<span class="n7-sev" style="color:{SEVERITY_COLORS.get(level, NAVY)}">{escape(level)}</span>'


def excerpt(where: str, text: str) -> str:
    return f'<div class="n7-excerpt"><span class="where">{escape(where)}</span>{escape(text)}</div>'


# ------------------------------------------------------------------ parcours


def stepper(current: int) -> str:
    """Fil du parcours : l'or avance jusqu'à l'étape en cours (`current` de 0 à 3 ; 4 = terminé)."""
    items = []
    for i, label in enumerate(JOURNEY):
        status = "done" if i < current else "current" if i == current else ""
        items.append(f'<div class="n7-step {status}">{i + 1}. {escape(label)}</div>')
    return f'<div class="n7-thread">{"".join(items)}</div>'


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
            rows.append(f'<div class="current">{escape(label)}…</div>')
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
