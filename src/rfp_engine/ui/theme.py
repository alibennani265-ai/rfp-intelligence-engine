"""Charte visuelle N7 Consulting et petits composants HTML de l'interface."""

from __future__ import annotations

from html import escape
from typing import Any

N7_RED = "#B40F22"
N7_RED_DARK = "#7A0A17"
INK = "#1F2430"
MUTED = "#6B7280"
LINE = "#E6E8EC"
VERDICT_COLORS = {"GO": "#15803D", "GO sous conditions": "#B45309", "NO-GO": "#B91C1C"}
SEVERITY_COLORS = {"bloquant": "#B91C1C", "majeur": "#B45309", "mineur": "#4B5563"}

CSS = f"""
<style>
  .block-container {{ padding-top: 3.2rem; max-width: 1200px; }}
  [data-testid="stSidebar"] {{ border-right: 1px solid {LINE}; }}
  .n7-brand {{ display:flex; align-items:center; gap:.7rem; margin:.2rem 0 1rem; }}
  .n7-logo {{ width:42px; height:42px; border-radius:10px; background:{N7_RED}; color:#fff;
              display:flex; align-items:center; justify-content:center; font-weight:800; font-size:1.05rem; }}
  .n7-brand b {{ display:block; color:{INK}; font-size:1.02rem; }}
  .n7-brand span {{ color:{MUTED}; font-size:.8rem; }}
  .n7-hero {{ border-radius:16px; padding:1.2rem 1.4rem; color:#fff; margin-bottom:1rem;
              background:linear-gradient(135deg, {N7_RED} 0%, {N7_RED_DARK} 100%); }}
  .n7-hero h1 {{ color:#fff; font-size:1.55rem; margin:0 0 .3rem; padding:0; }}
  .n7-hero p {{ margin:0; opacity:.92; }}
  .n7-chip {{ display:inline-block; padding:.12rem .6rem; border-radius:999px; font-size:.78rem;
              margin:.15rem .3rem .15rem 0; background:rgba(255,255,255,.18); color:#fff; }}
  .n7-chip.light {{ background:#F1F2F5; color:#374151; }}
  .n7-card {{ border:1px solid {LINE}; border-radius:14px; padding:1rem 1.1rem; background:#fff;
              margin-bottom:.8rem; }}
  .n7-card h4 {{ margin:0 0 .4rem; font-size:1rem; color:{INK}; }}
  .n7-verdict {{ border-radius:16px; padding:1.1rem 1.3rem; color:#fff; margin-bottom:.8rem; }}
  .n7-verdict .label {{ font-size:.8rem; text-transform:uppercase; letter-spacing:.06em; opacity:.85; }}
  .n7-verdict .value {{ font-size:2rem; font-weight:800; line-height:1.1; }}
  .n7-verdict .score {{ float:right; font-size:2rem; font-weight:800; }}
  .n7-bar {{ height:8px; background:#EEF0F3; border-radius:99px; overflow:hidden; margin:.35rem 0 .6rem; }}
  .n7-bar > span {{ display:block; height:100%; border-radius:99px; }}
  .n7-factor {{ font-size:.86rem; color:#374151; margin:.15rem 0; }}
  .n7-factor b {{ display:inline-block; min-width:2.6rem; }}
  .n7-sev {{ display:inline-block; padding:.08rem .5rem; border-radius:6px; font-size:.72rem; font-weight:700;
             color:#fff; text-transform:uppercase; margin-right:.4rem; }}
  .n7-muted {{ color:{MUTED}; font-size:.85rem; }}
  .n7-excerpt {{ border-left:3px solid {LINE}; padding:.2rem .7rem; color:#374151; font-size:.85rem;
                 margin:.4rem 0; }}
</style>
"""


def brand() -> str:
    return (
        '<div class="n7-brand"><div class="n7-logo">N7</div>'
        "<div><b>N7 Consulting</b><span>Analyse d'appels d'offres</span></div></div>"
    )


def hero(title: str, subtitle: str, chips: list[str]) -> str:
    chip_html = "".join(f'<span class="n7-chip">{escape(c)}</span>' for c in chips)
    return (
        f'<div class="n7-hero"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p>'
        f'<div style="margin-top:.6rem">{chip_html}</div></div>'
    )


def chips(items: list[str]) -> str:
    return "".join(f'<span class="n7-chip light">{escape(i)}</span>' for i in items)


def _bar_color(score: int) -> str:
    return "#15803D" if score >= 65 else "#B45309" if score >= 45 else "#B91C1C"


def verdict(decision: dict[str, Any]) -> str:
    color = VERDICT_COLORS.get(decision["verdict"], INK)
    blocking = ""
    if decision.get("blocking"):
        blocking = '<div style="margin-top:.4rem">Bloquant : ' + escape(" ; ".join(decision["blocking"])) + "</div>"
    return (
        f'<div class="n7-verdict" style="background:{color}"><span class="score">{decision["overall"]}/100</span>'
        f'<div class="label">Recommandation</div><div class="value">{escape(decision["verdict"])}</div>'
        f"{blocking}</div>"
    )


def axis(axis_data: dict[str, Any]) -> str:
    score = int(axis_data["score"])
    factors = "".join(
        f'<div class="n7-factor"><b style="color:{"#15803D" if f["delta"] > 0 else "#B91C1C" if f["delta"] < 0 else MUTED}">'
        f'{f["delta"]:+d}</b>{escape(f["label"])}</div>'
        for f in axis_data["factors"]
    )
    return (
        f'<div class="n7-card"><h4>{escape(axis_data["name"])} · {score}/100</h4>'
        f'<div class="n7-bar"><span style="width:{score}%;background:{_bar_color(score)}"></span></div>'
        f"{factors}</div>"
    )


def severity(level: str) -> str:
    return f'<span class="n7-sev" style="background:{SEVERITY_COLORS.get(level, INK)}">{escape(level)}</span>'


def excerpt(location: str, text: str) -> str:
    return f'<div class="n7-excerpt"><span class="n7-muted">{escape(location)}</span><br>{escape(text)}</div>'
