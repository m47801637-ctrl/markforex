"""FX Swing Desk - Forex & Currency Fundamental Sentiment Dashboard.

Run with:  streamlit run app.py
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:  # optional: let the user keep LLM keys in a local .env file
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is entirely optional
    pass

from src import ui
from src.config import (
    APP_TAGLINE,
    APP_TITLE,
    CURRENCIES,
    CURRENCY_CODES,
    EMA_FAST_DAILY,
    EMA_FAST_WEEKLY,
    EMA_SLOW_DAILY,
    EMA_SLOW_WEEKLY,
)
from src.market import ema, load_market, pair_frame, resample_weekly
from src.news import load_news
from src.scanner import build_scan, top_long, top_short
from src.sentiment import llm_available
from src.strength import pair_biases, score_currencies

st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")
ui.inject_css()


# ---------------------------------------------------------------------------
# Cached data access
# ---------------------------------------------------------------------------
@st.cache_data(ttl=900, show_spinner=False)
def _load_news(demo: bool, use_llm: bool):
    return load_news(demo=demo, use_llm=use_llm)


@st.cache_data(ttl=1800, show_spinner=False)
def _load_market(demo: bool):
    return load_market(demo=demo)


# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------
llm_ok, llm_desc = llm_available()

with st.sidebar:
    st.markdown("### ⚙️ Data controls")
    demo_mode = st.toggle(
        "Demo / mock data mode",
        value=True,
        help="On: curated headlines + simulated prices, no network or keys needed. "
             "Off: free RSS feeds + Yahoo Finance daily bars.",
    )
    lookback = st.select_slider(
        "Sentiment window", options=[7, 10, 14, 21, 30], value=14,
        help="Swing horizon in days. Headlines older than this are ignored by the score.",
    )
    impact_choice = st.radio(
        "News impact filter",
        ["High impact only", "High + medium"],
        index=0,
        help="High = rate decisions, CPI/PPI/PCE, GDP, payrolls, trade balance, geopolitics.",
    )
    use_llm = st.checkbox(
        "Use LLM classifier",
        value=False,
        disabled=not llm_ok,
        help="Optional. Set OPENAI_API_KEY or GEMINI_API_KEY in .env to enable. "
             "Falls back to the offline lexicon automatically.",
    )
    st.caption(f"LLM: {llm_desc}")
    if st.button("🔄 Refresh data", width="stretch"):
        st.cache_data.clear()

    st.divider()
    st.markdown("### 📐 Methodology")
    st.caption(
        "Score = tanh(1.6 × weighted mean sentiment) × confidence, on a −100…+100 scale. "
        "Weights: 7-day half-life decay × impact (High 1.0 / Medium 0.55). "
        "Pair bias = (base score − quote score) ÷ 2."
    )
    st.caption(
        "Technicals use **daily** and **weekly** bars only — no intraday data enters the "
        "signal. Confirmation needs the 1D EMA20/200 and 1W EMA10/30 stacks to agree "
        "with the macro bias."
    )

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
with st.spinner("Loading macro feed and price history…"):
    news_items, health = _load_news(demo_mode, use_llm)
    snapshot = _load_market(demo_mode)

if impact_choice == "High impact only":
    scorable = [item for item in news_items if item.impact == "High"]
else:
    scorable = news_items

scores = score_currencies(scorable, lookback)
biases = pair_biases(scores)
rows = build_scan(snapshot.legs, biases)

strongest = max(scores.values(), key=lambda s: s.score)
weakest = min(scores.values(), key=lambda s: s.score)
high_impact = sum(1 for item in scorable if item.age_days <= lookback)
confirmed = sum(1 for row in rows if row.confirmation == "Confirmed")

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown(
    "".join([
        '<div class="fx-hero">',
        "<div>",
        f"<h1>📊 {APP_TITLE}</h1>",
        f'<div class="fx-sub">{APP_TAGLINE}</div>',
        "</div>",
        '<div class="fx-hero-right">',
        f'<span class="fx-chip {"demo" if demo_mode else "live"}">'
        f'{"● DEMO DATA" if demo_mode else "● LIVE DATA"}</span>',
        f'<span class="fx-chip">{health.engine}</span>',
        f'<span class="fx-chip">{snapshot.source}</span>',
        f'<span class="fx-chip">1D / 1W only</span>',
        f'<span class="fx-chip">Updated {datetime.now(timezone.utc):%H:%M UTC}</span>',
        "</div>",
        "</div>",
    ]),
    unsafe_allow_html=True,
)

for note in snapshot.notes:
    st.caption(note)

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        ui.kpi("Strongest currency", f"{strongest.flag} {strongest.code}",
               f"{strongest.score:+.0f} · {strongest.badge.title()}", accent=ui.GREEN),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        ui.kpi("Weakest currency", f"{weakest.flag} {weakest.code}",
               f"{weakest.score:+.0f} · {weakest.badge.title()}", accent=ui.RED),
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        ui.kpi("Macro items in window", f"{high_impact}",
               f"{health.filtered} filtered as intraday noise", accent=ui.BLUE),
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        ui.kpi("Confirmed pairs", f"{confirmed}/{max(1, len(rows))}",
               "fundamentals agree with 1D & 1W trend", accent=ui.AMBER),
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 1. Currency strength heatmap
# ---------------------------------------------------------------------------
ui.section("1 · Currency strength & bias", f"{lookback}-day macro window · swing horizon")

st.markdown(ui.currency_grid([scores[c] for c in CURRENCY_CODES]), unsafe_allow_html=True)

chart_col, matrix_col = st.columns([1, 1.25])

with chart_col:
    ordered = sorted(CURRENCY_CODES, key=lambda c: scores[c].score)
    bar = go.Figure(
        go.Bar(
            x=[scores[c].score for c in ordered],
            y=[f"{CURRENCIES[c]['flag']} {c}" for c in ordered],
            orientation="h",
            marker=dict(color=[ui.score_color(scores[c].score) for c in ordered],
                        line=dict(width=0), cornerradius=6),
            text=[f"{scores[c].score:+.0f}" for c in ordered],
            textposition="outside",
            textfont=dict(color="#dbe7f7", size=11.5, family="Inter, sans-serif"),
            hovertemplate="%{y}: %{x:+.1f}<extra></extra>",
        )
    )
    bar.add_vline(x=0, line_color="#33507a", line_width=1)
    bar.update_layout(xaxis_range=[-108, 108], showlegend=False, bargap=0.42,
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    st.plotly_chart(ui.style_fig(bar, height=330), width="stretch",
                    config={"displayModeBar": False})

with matrix_col:
    matrix = {(b.base, b.quote): b.fund_score for b in biases}
    z, text = [], []
    for base in CURRENCY_CODES:
        z_row, t_row = [], []
        for quote in CURRENCY_CODES:
            value = 0.0 if base == quote else matrix.get((base, quote), -matrix.get((quote, base), 0.0))
            z_row.append(value)
            t_row.append("—" if base == quote else f"{value:+.0f}")
        z.append(z_row)
        text.append(t_row)

    heat = go.Figure(
        go.Heatmap(
            z=z,
            x=CURRENCY_CODES,
            y=CURRENCY_CODES,
            text=text,
            texttemplate="%{text}",
            textfont=dict(size=11, color="#eaf2ff", family="Inter, sans-serif"),
            colorscale=[
                [0.0, "#8f1d24"], [0.22, "#c9333b"], [0.42, "#5a2431"],
                [0.5, "#16233a"], [0.58, "#1c4436"], [0.78, "#128a5c"],
                [1.0, "#22c98a"],
            ],
            zmin=-100, zmax=100, zmid=0,
            xgap=3, ygap=3,
            hovertemplate="%{y} / %{x}<br>bias %{z:+.1f}<extra></extra>",
            colorbar=dict(thickness=8, outlinewidth=0, tickfont=dict(size=9, color="#7e93b0"),
                          title=dict(text="bias", font=dict(size=9, color="#7e93b0"))),
        )
    )
    heat.update_layout(yaxis=dict(autorange="reversed"))
    st.plotly_chart(ui.style_fig(heat, height=330), width="stretch",
                    config={"displayModeBar": False})
    st.caption("Rows = base currency, columns = quote currency. Positive (green) = long bias for the row currency.")

# ---------------------------------------------------------------------------
# 2. Swing trade pair scanner
# ---------------------------------------------------------------------------
ui.section("2 · Swing trade scanner", "strongest fundamentals vs weakest, confirmed by 1D & 1W trend")

long_col, short_col = st.columns(2, gap="large")
with long_col:
    st.markdown("**Long bias — strong base vs weak quote**")
    longs = top_long(rows, 3)
    if longs:
        for candidate in longs:
            st.markdown(ui.trade_card(candidate, "long"), unsafe_allow_html=True)
    else:
        st.info("No long-bias pair clears the fundamental threshold in this window.")
with short_col:
    st.markdown("**Short bias — weak base vs strong quote**")
    shorts = top_short(rows, 3)
    if shorts:
        for candidate in shorts:
            st.markdown(ui.trade_card(candidate, "short"), unsafe_allow_html=True)
    else:
        st.info("No short-bias pair clears the fundamental threshold in this window.")

if rows:
    table = pd.DataFrame(
        [
            {
                "Pair": f"{r.pair}",
                "Bias": r.bias_label,
                "Fund score": r.fund,
                "1D trend": r.tech.daily_trend,
                "1W trend": r.tech.weekly_trend,
                "Confirmation": r.confirmation,
                "RSI(14)": round(r.tech.rsi, 1),
                "ATR %": round(r.tech.atr_pct, 2),
                "Price": r.tech.close,
                "ATR stop": round(r.stop, 5),
                "2R target": round(r.target, 5),
                "Conviction": r.conviction,
            }
            for r in rows
        ]
    )
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        height=min(430, 42 + 33 * len(table)),
        column_config={
            "Fund score": st.column_config.NumberColumn(format="%+.1f", width="small"),
            "RSI(14)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f", width="small"),
            "ATR %": st.column_config.NumberColumn(format="%.2f%%", width="small"),
            "Price": st.column_config.NumberColumn(format="%.5f", width="small"),
            "ATR stop": st.column_config.NumberColumn(format="%.5f", width="small"),
            "2R target": st.column_config.NumberColumn(format="%.5f", width="small"),
            "Conviction": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d", width="small"),
        },
    )

    st.markdown("#### 🔍 Pair deep-dive — daily & weekly structure")
    options = {f"{r.pair} · {r.bias_label} · {r.confirmation}": r for r in rows}
    choice = st.selectbox("Inspect pair", list(options), label_visibility="collapsed")
    row = options[choice]

    daily = pair_frame(snapshot.legs, row.base, row.quote)
    weekly = resample_weekly(daily)

    d_col, w_col = st.columns(2)

    def price_chart(frame, fast_span: int, slow_span: int, title: str, bars: int) -> go.Figure:
        view = frame.tail(bars)
        fast = ema(frame["Close"], fast_span).tail(bars)
        slow = ema(frame["Close"], slow_span).tail(bars)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=view.index, y=view["Close"], name="Close",
                                 line=dict(color="#5b8cff", width=2), fill="tozeroy",
                                 fillcolor="rgba(91,140,255,.09)",
                                 hovertemplate="%{x|%d %b %Y}<br>Close %{y:.5f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=view.index, y=fast, name=f"EMA {fast_span}",
                                 line=dict(color="#f5b73d", width=1.3)))
        fig.add_trace(go.Scatter(x=view.index, y=slow, name=f"EMA {slow_span}",
                                 line=dict(color="#22d3ee", width=1.3)))
        lo, hi = float(view["Close"].min()), float(view["Close"].max())
        if slow_span == EMA_SLOW_DAILY:
            lo, hi = min(lo, row.stop), max(hi, row.target)
        pad = (hi - lo) * 0.06 or hi * 0.01
        fig.update_yaxes(range=[lo - pad, hi + pad])
        if slow_span == EMA_SLOW_DAILY:
            fig.add_hline(y=row.stop, line=dict(color=ui.RED, width=1, dash="dot"),
                          annotation_text="ATR stop", annotation_font=dict(size=9, color=ui.RED))
            fig.add_hline(y=row.target, line=dict(color=ui.GREEN, width=1, dash="dot"),
                          annotation_text="2R target", annotation_font=dict(size=9, color=ui.GREEN))
        fig.update_layout(hovermode="x unified")
        return ui.style_fig(fig, height=330, title=title)

    with d_col:
        st.plotly_chart(
            price_chart(daily, EMA_FAST_DAILY, EMA_SLOW_DAILY, f"{row.pair} · Daily (1D)", 400),
            width="stretch", config={"displayModeBar": False},
        )
    with w_col:
        st.plotly_chart(
            price_chart(weekly, EMA_FAST_WEEKLY, EMA_SLOW_WEEKLY, f"{row.pair} · Weekly (1W)", 160),
            width="stretch", config={"displayModeBar": False},
        )

    st.caption(
        f"1D: price {'above' if row.tech.close > row.tech.ema_fast else 'below'} EMA{EMA_FAST_DAILY}, "
        f"EMA{EMA_FAST_DAILY} {'above' if row.tech.ema_fast > row.tech.ema_slow else 'below'} EMA{EMA_SLOW_DAILY} · "
        f"1W: price {'above' if row.tech.weekly_close > row.tech.weekly_fast else 'below'} EMA{EMA_FAST_WEEKLY}, "
        f"EMA{EMA_FAST_WEEKLY} {'above' if row.tech.weekly_fast > row.tech.weekly_slow else 'below'} EMA{EMA_SLOW_WEEKLY} · "
        f"RSI {row.tech.rsi:.0f} ({row.rsi_flag}) · daily ATR {row.tech.atr_pct:.2f}% of price."
    )
else:
    st.info("No pairs currently clear the ±15 fundamental bias threshold. Widen the sentiment window or impact filter.")

# ---------------------------------------------------------------------------
# 3. Macro news feed
# ---------------------------------------------------------------------------
ui.section("3 · Macro news & source feed", "high-impact drivers only · each item scored for the affected currency")

f1, f2, f3 = st.columns([1.1, 1.1, 1.6])
with f1:
    ccy_filter = st.multiselect("Currency", CURRENCY_CODES, default=[])
with f2:
    impact_opts = ["High", "Medium"]
    impact_filter = st.multiselect("Impact", impact_opts, default=impact_opts)
with f3:
    search = st.text_input("Search headlines", placeholder="e.g. inflation, Fed, repo rate, tariff…")

filtered = [
    item
    for item in news_items
    if item.age_days <= lookback
    and (not ccy_filter or bool(set(item.sentiments) & set(ccy_filter)))
    and (not impact_filter or item.impact in impact_filter)
    and (not search or search.lower() in item.headline.lower() or search.lower() in item.summary.lower())
]

st.caption(
    f"{len(filtered)} headlines in the last {lookback} days · "
    f"{sum(1 for i in filtered if i.impact == 'High')} high impact · "
    f"{health.filtered} items filtered as intraday / non-macro noise"
)

if filtered:
    for item in filtered[:60]:
        st.markdown(ui.news_card(item), unsafe_allow_html=True)
else:
    st.info("No headlines match the current filters. Switch on demo mode or widen the window.")

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    "⚠️ Research tool, not investment advice. Sentiment scores are derived automatically from public "
    "headlines and can be wrong or stale. Demo mode uses curated mock headlines and simulated prices. "
    "Always confirm levels on your own charts before risking capital."
)
