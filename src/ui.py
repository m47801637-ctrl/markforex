"""Presentation helpers: theme CSS, colour ramps and HTML card renderers.

All HTML is emitted as single-line strings because Streamlit's markdown
renderer treats indented lines as code blocks.
"""

from __future__ import annotations

import html
from datetime import timezone

import plotly.graph_objects as go
import streamlit as st

from src.config import CURRENCIES
from src.news import NewsItem
from src.sentiment import category_label
from src.strength import CurrencyScore

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
GREEN = "#19c37d"
GREEN_SOFT = "#3ddc97"
RED = "#f2555a"
RED_SOFT = "#fb7185"
AMBER = "#f5b73d"
BLUE = "#5b8cff"
CYAN = "#22d3ee"
MUTED = "#798dab"
PANEL = "#0d1728"
LINE = "#1e2f4b"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #060a12;
  --panel: #0d1728;
  --panel-2: #101d31;
  --line: #1e2f4b;
  --line-soft: #17253c;
  --text: #eaf1fb;
  --text-2: #aabdd8;
  --muted: #798dab;
  --accent: #5b8cff;
  --accent-2: #22d3ee;
  --green: #19c37d;
  --red: #f2555a;
  --amber: #f5b73d;
}

html, body, [class*="css"], .stApp, button, input, textarea, select {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  -webkit-font-smoothing: antialiased;
}
.stApp {
  background:
    radial-gradient(1100px 520px at 6% -14%, rgba(91,140,255,.14), transparent 62%),
    radial-gradient(900px 460px at 96% -6%, rgba(34,211,238,.10), transparent 58%),
    linear-gradient(180deg, #080e19 0%, #070b12 58%, #05080f 100%);
  background-attachment: fixed;
}
header[data-testid="stHeader"] { background: transparent; }
h1, h2, h3, h4 { color: var(--text) !important; letter-spacing: -.02em; }
p, span, div, label { color: var(--text-2); }
[data-testid="stCaptionContainer"], .stCaption { color: var(--muted) !important; }
a { color: var(--accent); }
hr { border-color: var(--line) !important; }

.block-container { padding: 1.5rem 2.2rem 3rem; max-width: 1560px; }

/* sidebar */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0a1424 0%, #080e19 62%, #070c15 100%);
  border-right: 1px solid var(--line);
}
section[data-testid="stSidebar"] .block-container { padding-top: 1.3rem; }
section[data-testid="stSidebar"] h3 {
  font-size: 12px !important; text-transform: uppercase; letter-spacing: .13em;
  color: #93a8c5 !important; font-weight: 700; margin-bottom: .4rem;
}
section[data-testid="stSidebar"] .stButton>button { width: 100%; }

/* inputs */
div[data-baseweb="select"]>div, div[data-baseweb="input"]>div,
div[data-baseweb="base-input"] {
  background: var(--panel) !important; border-color: var(--line) !important;
  border-radius: 10px !important;
}
div[data-baseweb="select"]>div:hover, div[data-baseweb="input"]>div:hover {
  border-color: #2c4670 !important;
}
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
[data-testid="stAlert"] { border-radius: 12px; border: 1px solid var(--line); }

/* hero */
.fx-hero {
  position: relative; overflow: hidden; display: flex; flex-wrap: wrap;
  align-items: center; gap: 14px; padding: 22px 26px; border-radius: 20px;
  background:
    radial-gradient(560px 200px at 100% 0%, rgba(91,140,255,.18), transparent 70%),
    linear-gradient(120deg, #101f36 0%, #0b1526 60%, #0d1a2c 100%);
  border: 1px solid #243a58;
  box-shadow: 0 26px 60px -42px #000, inset 0 1px 0 rgba(255,255,255,.05);
  margin-bottom: 10px;
}
.fx-hero::before {
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: linear-gradient(90deg, #5b8cff 0%, #22d3ee 42%, transparent 88%);
}
.fx-hero h1 { font-size: 27px; margin: 0; font-weight: 800; letter-spacing: -.03em; }
.fx-hero .fx-sub { color: #9db3d1; font-size: 13.5px; margin-top: 5px; max-width: 720px; }
.fx-hero-right { margin-left: auto; display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.fx-chip {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px;
  border-radius: 999px; font-size: 11.5px; font-weight: 600;
  border: 1px solid #25405f; background: rgba(15,27,46,.9); color: #a9c2e0;
  white-space: nowrap; backdrop-filter: blur(4px);
}
.fx-chip.demo { border-color: #7d5d13; background: rgba(42,33,16,.85); color: #f7d074; }
.fx-chip.live { border-color: #17664a; background: rgba(12,42,32,.85); color: #4ade9c; }

/* currency cards */
.fx-ccy-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 10px; }
@media (max-width: 1280px) { .fx-ccy-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
@media (max-width: 780px) { .fx-ccy-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.fx-card {
  position: relative; overflow: hidden; border-radius: 15px; padding: 14px 15px 13px;
  background: linear-gradient(165deg, #101d31 0%, #0c1524 100%);
  border: 1px solid var(--line); min-height: 158px;
  box-shadow: 0 14px 30px -26px #000;
  transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
}
.fx-card:hover {
  transform: translateY(-2px); border-color: #2d4a72;
  box-shadow: 0 20px 38px -26px #000;
}
.fx-card::before {
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: linear-gradient(90deg, var(--c, #5b8cff), transparent 92%);
}
.fx-card .fx-ccy-row { display: flex; align-items: center; gap: 7px; }
.fx-card .fx-code { font-weight: 800; font-size: 15px; color: var(--text); letter-spacing: .04em; }
.fx-card .fx-flag { font-size: 15px; line-height: 1; }
.fx-card .fx-bank {
  margin-left: auto; font-size: 9.5px; font-weight: 700; letter-spacing: .06em;
  color: #7f94b1; border: 1px solid var(--line-soft); background: #0a1322;
  padding: 2px 6px; border-radius: 6px;
}
.fx-score { font-size: 31px; font-weight: 800; line-height: 1.02; margin: 9px 0 7px;
  letter-spacing: -.035em; font-variant-numeric: tabular-nums; white-space: nowrap; }
.fx-badge { display: inline-block; padding: 3px 7px; border-radius: 7px; font-size: 8.8px;
  font-weight: 800; letter-spacing: .05em; white-space: nowrap; }
.fx-mini { font-size: 10.5px; color: #7e93b0; margin-top: 9px; line-height: 1.45; }
.fx-mini b { color: #b9cde6; font-weight: 600; }
.fx-bar { position: relative; height: 6px; border-radius: 99px; background: #16233a; margin-top: 10px; }
.fx-bar .fx-zero { position: absolute; left: 50%; top: -3px; bottom: -3px; width: 1px; background: #2f4a6e; }
.fx-bar .fx-fill { position: absolute; top: 0; bottom: 0; border-radius: 99px; }

/* section headings */
.fx-section { display: flex; align-items: center; gap: 11px; margin: 30px 0 8px; }
.fx-section .fx-rule { width: 3px; height: 19px; border-radius: 3px;
  background: linear-gradient(180deg, #5b8cff, #22d3ee); }
.fx-section h3 { margin: 0; font-size: 17px; font-weight: 700; }
.fx-section .fx-hint { font-size: 12px; color: var(--muted); }

/* kpi */
.fx-kpi {
  position: relative; overflow: hidden; border-radius: 14px; padding: 13px 15px 12px;
  min-height: 112px; display: flex; flex-direction: column; justify-content: center;
  background: linear-gradient(165deg, #101d31, #0c1524);
  border: 1px solid var(--line); box-shadow: 0 14px 28px -26px #000;
}
.fx-kpi::before {
  content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: var(--c, #5b8cff);
}
.fx-kpi .fx-label { font-size: 10.5px; text-transform: uppercase; letter-spacing: .08em;
  color: #7f94b1; font-weight: 700; }
.fx-kpi .fx-value { font-size: 20px; white-space: nowrap; font-weight: 800; color: var(--text); margin-top: 4px;
  letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
.fx-kpi .fx-note { font-size: 11px; color: var(--muted); margin-top: 3px; }

/* pills */
.fx-pill { display: inline-block; padding: 2.5px 8px; border-radius: 6px; font-size: 10px;
  font-weight: 700; letter-spacing: .04em; text-transform: uppercase; }
.fx-pill.high { background: rgba(242,85,90,.14); color: #ff9aa0; border: 1px solid rgba(242,85,90,.34); }
.fx-pill.medium { background: rgba(245,183,61,.12); color: #ecc977; border: 1px solid rgba(245,183,61,.30); }
.fx-pill.cat { background: rgba(91,140,255,.12); color: #9dbdf7; border: 1px solid rgba(91,140,255,.28); }
.fx-pill.ccy { background: rgba(34,211,238,.10); color: #a9e8f4; border: 1px solid rgba(34,211,238,.26); font-weight: 800; }

/* news */
.fx-news {
  border-radius: 14px; padding: 14px 16px; background: linear-gradient(170deg, #0f1929, #0c1421);
  border: 1px solid var(--line-soft); margin-bottom: 10px; border-left: 3px solid #2a4166;
  transition: border-color .18s ease, transform .18s ease, box-shadow .18s ease;
}
.fx-news:hover { border-color: #2d4a72; border-left-color: #3d6493; transform: translateX(2px);
  box-shadow: 0 16px 32px -28px #000; }
.fx-news.pos { border-left-color: #19c37d; }
.fx-news.neg { border-left-color: #f2555a; }
.fx-news.neu { border-left-color: #f5b73d; }
.fx-news .fx-top { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin-bottom: 8px; }
.fx-news .fx-meta { font-size: 11px; color: var(--muted); margin-left: auto; }
.fx-news .fx-headline { font-size: 14.5px; font-weight: 600; color: var(--text); line-height: 1.42; margin-bottom: 7px; }
.fx-news .fx-headline a { color: var(--text); text-decoration: none; }
.fx-news .fx-headline a:hover { color: #9dbdf7; text-decoration: underline; }
.fx-news .fx-why { font-size: 12.5px; color: #a6bcd8; line-height: 1.55; }
.fx-news .fx-why b { color: #d3e2f4; }
.fx-news .fx-foot { font-size: 11px; color: #6f849f; margin-top: 9px; }

/* trade cards */
.fx-trade {
  border-radius: 15px; padding: 14px 15px; background: linear-gradient(160deg, #101e33, #0b1424);
  border: 1px solid #223a5a; box-shadow: 0 16px 34px -30px #000; overflow: hidden;
  display: flex; flex-direction: column; margin-bottom: 10px;
  transition: transform .18s ease, box-shadow .18s ease;
}
.fx-trade:hover { transform: translateY(-2px); box-shadow: 0 22px 40px -30px #000; }
.fx-trade .fx-pair { font-size: 17px; font-weight: 800; color: var(--text); letter-spacing: .01em;
  font-variant-numeric: tabular-nums; }
.fx-trade .fx-tag { font-size: 9.5px; font-weight: 800; letter-spacing: .07em; padding: 3px 8px; border-radius: 6px; }
.fx-trade .fx-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; margin-top: 12px; }
.fx-trade .fx-cell { min-width: 0; background: #0a1322; border: 1px solid var(--line-soft); border-radius: 9px; padding: 7px 9px; }
.fx-trade .fx-k { font-size: 9px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted);
  font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fx-trade .fx-v { font-size: 12px; font-weight: 700; color: #dfe9f7; margin-top: 2px;
  font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fx-trade .fx-conf { margin-top: auto; display: flex; align-items: center; justify-content: space-between; margin-top: 11px;
  font-size: 10px; color: var(--muted); font-weight: 600; letter-spacing: .05em; text-transform: uppercase; }
.fx-trade .fx-track { flex: 1; height: 4px; margin: 0 10px; border-radius: 99px; background: #16233a; overflow: hidden; }
.fx-trade .fx-track span { display: block; height: 100%; border-radius: 99px; }

/* dataframe + buttons */
div[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 12px; }
.stButton>button {
  background: linear-gradient(180deg, #1a3454, #152a44); color: #dbe9f8;
  border: 1px solid #2a4a72; border-radius: 10px; font-weight: 600;
  transition: background .16s ease, border-color .16s ease;
}
.stButton>button:hover { background: linear-gradient(180deg, #22436b, #1a3454); border-color: #3a6a9e; }

::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-track { background: #080e19; }
::-webkit-scrollbar-thumb { background: #1d2f4a; border-radius: 99px; }
::-webkit-scrollbar-thumb:hover { background: #27415f; }

@media (max-width: 900px) {
  .block-container { padding: 1.2rem 1rem 2.4rem; }
  .fx-hero-right { margin-left: 0; justify-content: flex-start; }
  .fx-card { min-height: 0; }
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def score_color(score: float) -> str:
    if score >= 55:
        return GREEN
    if score >= 22:
        return GREEN_SOFT
    if score > -22:
        return AMBER
    if score > -55:
        return RED_SOFT
    return RED


def badge_html(score: float) -> str:
    label = "NEUTRAL"
    if score >= 55:
        label = "STRONG BULLISH"
    elif score >= 22:
        label = "BULLISH"
    elif score <= -55:
        label = "STRONG BEARISH"
    elif score <= -22:
        label = "BEARISH"
    color = score_color(score)
    return (
        f'<span class="fx-badge" style="background:{color}1f;color:{color};'
        f'border:1px solid {color}55">{label}</span>'
    )


def fmt_price(value: float) -> str:
    if value >= 1000:
        return f"{value:,.2f}"
    if value >= 100:
        return f"{value:.2f}"
    if value >= 10:
        return f"{value:.3f}"
    if value >= 1:
        return f"{value:.4f}"
    return f"{value:.5f}"


def currency_card(info: CurrencyScore) -> str:
    color = score_color(info.score)
    width = min(50.0, abs(info.score) / 2.0)
    sign = "+" if info.score > 0 else ""
    anchor = "left:50%" if info.score >= 0 else "right:50%"
    meta = CURRENCIES[info.code]
    return "".join([
        f'<div class="fx-card" style="--c:{color}">',
        '<div class="fx-ccy-row">',
        f'<span class="fx-flag">{meta["flag"]}</span>',
        f'<span class="fx-code">{info.code}</span>',
        f'<span class="fx-bank">{meta["bank_short"]}</span>',
        "</div>",
        f'<div class="fx-score" style="color:{color}">{sign}{info.score:.0f}</div>',
        badge_html(info.score),
        '<div class="fx-bar"><span class="fx-zero"></span>'
        f'<span class="fx-fill" style="{anchor};width:{width:.1f}%;background:{color}"></span></div>',
        f'<div class="fx-mini"><b>{info.n_items}</b> items · <b>{info.n_high}</b> high impact'
        f' · conf <b>{info.confidence:.0%}</b></div>',
        "</div>",
    ])


def currency_grid(score_list: list[CurrencyScore]) -> str:
    cards = "".join(currency_card(info) for info in score_list)
    return f'<div class="fx-ccy-grid">{cards}</div>'


def kpi(label: str, value: str, note: str = "", accent: str = BLUE) -> str:
    return (
        f'<div class="fx-kpi" style="--c:{accent}">'
        f'<div class="fx-label">{label}</div>'
        f'<div class="fx-value">{value}</div><div class="fx-note">{note}</div></div>'
    )


def trade_card(row, kind: str) -> str:
    long_side = kind == "long"
    color = GREEN if long_side else RED
    label = "LONG BIAS" if long_side else "SHORT BIAS"
    confirm = row.confirmation
    confirm_color = GREEN if confirm == "Confirmed" else AMBER if confirm == "Partial" else RED
    stop = row.tech.stop_long if long_side else row.tech.close + (row.tech.close - row.tech.stop_long)
    target = row.tech.target_long if long_side else row.tech.close - (row.tech.target_long - row.tech.close)
    flags = f'{CURRENCIES[row.base]["flag"]}{CURRENCIES[row.quote]["flag"]}'
    return "".join([
        f'<div class="fx-trade" style="border-color:{color}3d">',
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px">',
        f'<span class="fx-pair">{flags} {row.pair}</span>',
        f'<span class="fx-tag" style="background:{color}22;color:{color};border:1px solid {color}55">{label}</span>',
        "</div>",
        '<div class="fx-grid">',
        f'<div class="fx-cell"><div class="fx-k">Fundamental score</div>'
        f'<div class="fx-v" style="color:{color}">{row.fund:+.0f}</div></div>',
        f'<div class="fx-cell"><div class="fx-k">Confirmation</div>'
        f'<div class="fx-v" style="color:{confirm_color}">{confirm}</div></div>',
        f'<div class="fx-cell"><div class="fx-k">1D / 1W trend</div>'
        f'<div class="fx-v">{row.tech.daily_trend} / {row.tech.weekly_trend}</div></div>',
        f'<div class="fx-cell"><div class="fx-k">Stop / 2R target</div>'
        f'<div class="fx-v">{fmt_price(stop)} / {fmt_price(target)}</div></div>',
        "</div>",
        '<div class="fx-conf"><span>Conviction</span>'
        f'<span class="fx-track"><span style="width:{row.conviction}%;background:{color}"></span></span>'
        f'<span>{row.conviction}/100</span></div>',
        "</div>",
    ])


def news_card(item: NewsItem) -> str:
    primary = item.primary_currency
    flag = CURRENCIES.get(primary, {}).get("flag", "🌐")
    score = item.sentiment
    css_class = "pos" if score > 0.12 else "neg" if score < -0.12 else "neu"
    impact_class = "high" if item.impact == "High" else "medium"
    published = item.published.astimezone(timezone.utc)
    age = item.age_days
    age_label = f"{age * 24:.0f}h ago" if age < 1 else f"{age:.0f}d ago"
    headline = html.escape(item.headline)
    if item.url:
        headline = f'<a href="{html.escape(item.url)}" target="_blank" rel="noopener">{headline}</a>'
    drivers = ""
    if item.drivers:
        drivers = " · signals: " + ", ".join(html.escape(d) for d in item.drivers)
    tone = score_color(score * 100)
    return "".join([
        f'<div class="fx-news {css_class}">',
        '<div class="fx-top">',
        f'<span class="fx-pill ccy">{flag} {primary}</span>',
        f'<span class="fx-pill {impact_class}">{item.impact} impact</span>',
        f'<span class="fx-pill cat">{category_label(item.category)}</span>',
        f'<span class="fx-meta">{html.escape(item.source)} · {published:%d %b %Y} · {age_label}</span>',
        "</div>",
        f'<div class="fx-headline">{headline}</div>',
        f'<div class="fx-why"><b>Why it matters for swing traders:</b> {html.escape(item.summary)}</div>',
        f'<div class="fx-foot">Sentiment <b style="color:{tone}">{score:+.2f}</b>'
        f' · engine: {item.engine}{drivers}</div>',
        "</div>",
    ])


def section(title: str, hint: str = "") -> None:
    st.markdown(
        f'<div class="fx-section"><span class="fx-rule"></span>'
        f'<h3>{title}</h3><span class="fx-hint">{hint}</span></div>',
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, height: int = 320, title: str = "") -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=14, t=46 if title else 16, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#98adc9", size=11),
        title=dict(text=title, x=0, xanchor="left", pad=dict(l=2),
                   font=dict(size=12.5, color="#cfe0f5", family="Inter, sans-serif")),
        xaxis=dict(gridcolor="rgba(30,47,75,.55)", zeroline=False,
                   linecolor="rgba(30,47,75,.9)", tickfont=dict(color="#8ba1bf", size=10.5)),
        yaxis=dict(gridcolor="rgba(30,47,75,.55)", zeroline=False,
                   linecolor="rgba(30,47,75,.9)", tickfont=dict(color="#8ba1bf", size=10.5)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=1, xanchor="right",
                    bgcolor="rgba(0,0,0,0)", font=dict(size=10.5, color="#a9bdd9")),
        hovermode="closest",
        hoverlabel=dict(bgcolor="#0d1728", bordercolor="#2c4670",
                        font=dict(color="#eaf1fb", family="Inter", size=11)),
    )
    return fig
