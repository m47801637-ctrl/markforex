"""Price / technical layer.

Yahoo Finance only needs six USD legs for the whole seven-currency universe;
every other pair is derived as ``(USD per base) / (USD per quote)``. Technicals
are then computed on **daily** bars and on **weekly** bars resampled from daily
data - no intraday timeframe exists anywhere in this module by design.

If Yahoo is unreachable, a deterministic simulated series is produced so the UI
still renders; the snapshot is clearly labelled so nobody mistakes it for live
prices.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.config import (
    ATR_PERIOD,
    ATR_STOP_MULT,
    ATR_TARGET_MULT,
    CURRENCIES,
    CURRENCY_CODES,
    DEMO_BARS,
    DEMO_PROFILE,
    PAIR_UNIVERSE,
    EMA_FAST_DAILY,
    EMA_SLOW_DAILY,
    EMA_FAST_WEEKLY,
    EMA_SLOW_WEEKLY,
    RSI_PERIOD,
    USD_LEG_SYMBOLS,
)

OHLC = ["Open", "High", "Low", "Close"]
WEEKLY_RULE = "W-FRI"


# ---------------------------------------------------------------------------
# Snapshot container
# ---------------------------------------------------------------------------
@dataclass
class MarketSnapshot:
    legs: dict[str, pd.DataFrame]          # ccy -> "USD per 1 unit" daily OHLC
    source: str
    is_demo: bool
    fetched_at: datetime
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Live download
# ---------------------------------------------------------------------------
def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise ValueError("empty frame")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns={c: str(c).title() for c in df.columns})
    missing = [c for c in OHLC if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    out = df[OHLC].dropna(subset=["Close"]).copy()
    index = pd.to_datetime(out.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_localize(None)
    out.index = index.normalize()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    if len(out) < 260:
        raise ValueError(f"only {len(out)} bars")
    return out


def _download(symbol: str, years: int = 4) -> pd.DataFrame:
    import yfinance as yf

    frame = yf.Ticker(symbol).history(period=f"{years}y", interval="1d", auto_adjust=True)
    return _normalise(frame)


def _to_usd_per_unit(df: pd.DataFrame, mode: str) -> pd.DataFrame:
    if mode == "usd_per_unit":
        return df[OHLC].copy()
    # units-per-USD series: invert, and swap high/low because of the reciprocal.
    out = pd.DataFrame(index=df.index)
    out["Open"] = 1.0 / df["Open"]
    out["High"] = 1.0 / df["Low"]
    out["Low"] = 1.0 / df["High"]
    out["Close"] = 1.0 / df["Close"]
    return out


def fetch_live_legs() -> tuple[dict[str, pd.DataFrame], list[str]]:
    legs: dict[str, pd.DataFrame] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            pool.submit(_download, symbol): (ccy, mode)
            for ccy, (symbol, mode) in USD_LEG_SYMBOLS.items()
        }
        for future in as_completed(futures):
            ccy, mode = futures[future]
            try:
                legs[ccy] = _to_usd_per_unit(future.result(), mode)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{ccy} ({USD_LEG_SYMBOLS[ccy][0]}): {type(exc).__name__}: {exc}")
    return legs, errors


# ---------------------------------------------------------------------------
# Simulated fallback (deterministic, story-consistent)
# ---------------------------------------------------------------------------
def _demo_leg(ccy: str, index: pd.DatetimeIndex) -> pd.DataFrame:
    profile = DEMO_PROFILE[ccy]
    rng = np.random.default_rng(profile["seed"])
    n = len(index)
    t = np.arange(n)
    drift = profile["annual_drift"] / 252.0
    vol = profile["daily_vol"]

    # Gentle Ornstein-Uhlenbeck pull toward a drifting trend line: keeps the
    # directional story while letting RSI / EMA structure breathe like real FX.
    log_start = np.log(profile["start"])
    log_trend = log_start + drift * t
    log_path = np.empty(n)
    log_path[0] = log_start
    theta = 0.012
    shocks = rng.normal(size=n) * vol
    for i in range(1, n):
        log_path[i] = log_path[i - 1] + drift + shocks[i] - theta * (log_path[i - 1] - log_trend[i - 1])
    close = np.exp(log_path)

    span = np.abs(rng.normal(0.0, 0.0022, n))
    high = close * (1.0 + span)
    low = close * (1.0 - span * 0.9)
    prev = np.concatenate([[close[0]], close[:-1]])
    open_ = prev * (1.0 + rng.normal(0.0, 0.0011, n))

    frame = pd.DataFrame(
        {"Open": open_, "High": np.maximum.reduce([open_, close, high]),
         "Low": np.minimum.reduce([open_, close, low]), "Close": close},
        index=index,
    )
    return frame


def demo_legs(bars: int = DEMO_BARS) -> dict[str, pd.DataFrame]:
    index = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=bars)
    legs = {ccy: _demo_leg(ccy, index) for ccy in DEMO_PROFILE}
    legs["USD"] = pd.DataFrame(
        {c: np.ones(bars) for c in OHLC}, index=index
    )
    return legs


# ---------------------------------------------------------------------------
# Public loader
# ---------------------------------------------------------------------------
def load_market(demo: bool = True) -> MarketSnapshot:
    notes: list[str] = []
    if not demo:
        legs, errors = fetch_live_legs()
        if errors:
            notes.append("Live price download incomplete - falling back to simulated series:")
            notes.extend(f"&nbsp;&nbsp;{e}" for e in errors)
            legs = demo_legs()
            legs["USD"] = _usd_leg(legs)
            return MarketSnapshot(legs, "Simulated (Yahoo Finance unavailable)", True,
                                  datetime.now(timezone.utc), notes)
        legs["USD"] = _usd_leg(legs)
        return MarketSnapshot(legs, "Yahoo Finance - daily bars", False, datetime.now(timezone.utc), notes)

    legs = demo_legs()
    return MarketSnapshot(
        legs,
        "Simulated demo series (deterministic)",
        True,
        datetime.now(timezone.utc),
        ["Demo mode is on: prices are synthetic but internally consistent."],
    )


def _usd_leg(legs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    index = legs[next(iter(legs))].index
    for frame in legs.values():
        index = index.union(frame.index)
    index = pd.DatetimeIndex(sorted(index))
    return pd.DataFrame({c: np.ones(len(index)) for c in OHLC}, index=index)


# ---------------------------------------------------------------------------
# Cross-rate construction
# ---------------------------------------------------------------------------
def pair_frame(legs: dict[str, pd.DataFrame], base: str, quote: str) -> pd.DataFrame:
    """Daily OHLC for ``base/quote`` derived from the USD legs."""
    if base == quote:
        raise ValueError("a pair needs two different currencies")

    base_df = legs[base]
    quote_df = legs[quote]
    index = base_df.index.intersection(quote_df.index)
    base_df = base_df.reindex(index).ffill()
    quote_df = quote_df.reindex(index).ffill()

    frame = pd.DataFrame(index=index)
    for column in OHLC:
        frame[column] = base_df[column].to_numpy() / quote_df[column].to_numpy()
    frame = frame.dropna()
    frame = frame[frame["Close"] > 0]
    return frame


def resample_weekly(frame: pd.DataFrame) -> pd.DataFrame:
    weekly = frame.resample(WEEKLY_RULE).agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    )
    return weekly.dropna(subset=["Close"])


# ---------------------------------------------------------------------------
# Indicators
# ---------------------------------------------------------------------------
def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(series: pd.Series, period: int = RSI_PERIOD) -> float:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    if avg_loss.iloc[-1] == 0:
        return 100.0
    rs = avg_gain.iloc[-1] / avg_loss.iloc[-1]
    return float(100 - 100 / (1 + rs))


def atr(frame: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    prev_close = frame["Close"].shift(1)
    true_range = pd.concat(
        [
            frame["High"] - frame["Low"],
            (frame["High"] - prev_close).abs(),
            (frame["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return float(true_range.ewm(alpha=1 / period, adjust=False).mean().iloc[-1])


@dataclass
class TechState:
    close: float
    ema_fast: float
    ema_slow: float
    weekly_close: float
    weekly_fast: float
    weekly_slow: float
    rsi: float
    atr: float
    atr_pct: float
    daily_score: float
    weekly_score: float
    tech_score: float
    daily_trend: str
    weekly_trend: str

    @property
    def stop_long(self) -> float:
        return self.close - ATR_STOP_MULT * self.atr

    @property
    def target_long(self) -> float:
        return self.close + ATR_TARGET_MULT * self.atr


def _trend_label(score: float) -> str:
    if score >= 0.6:
        return "Uptrend"
    if score <= -0.6:
        return "Downtrend"
    if score > 0.0:
        return "Weak up"
    if score < 0.0:
        return "Weak down"
    return "Flat"


def technicals(frame: pd.DataFrame) -> TechState:
    daily = frame.dropna()
    weekly = resample_weekly(daily).dropna()

    close = float(daily["Close"].iloc[-1])
    ema_fast = float(ema(daily["Close"], EMA_FAST_DAILY).iloc[-1])
    ema_slow_series = ema(daily["Close"], EMA_SLOW_DAILY)
    ema_slow = float(ema_slow_series.iloc[-1])

    w_close = float(weekly["Close"].iloc[-1])
    w_fast = float(ema(weekly["Close"], EMA_FAST_WEEKLY).iloc[-1])
    w_slow = float(ema(weekly["Close"], EMA_SLOW_WEEKLY).iloc[-1])

    # Daily: price vs 20 EMA and 20/200 EMA structure (each leg is +/-0.5).
    daily_score = 0.5 * np.sign(close - ema_fast) + 0.5 * np.sign(ema_fast - ema_slow)
    # Weekly: price vs weekly 10 EMA and 10/30 EMA structure.
    weekly_score = 0.5 * np.sign(w_close - w_fast) + 0.5 * np.sign(w_fast - w_slow)
    tech_score = float(np.clip(0.6 * daily_score + 0.4 * weekly_score, -1.0, 1.0))

    atr_value = atr(daily)
    return TechState(
        close=close,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        weekly_close=w_close,
        weekly_fast=w_fast,
        weekly_slow=w_slow,
        rsi=rsi(daily["Close"]),
        atr=atr_value,
        atr_pct=(atr_value / close * 100) if close else 0.0,
        daily_score=float(daily_score),
        weekly_score=float(weekly_score),
        tech_score=tech_score,
        daily_trend=_trend_label(float(daily_score)),
        weekly_trend=_trend_label(float(weekly_score)),
    )


def pair_label(base: str, quote: str) -> str:
    return f"{base}/{quote}"


def flag_pair(base: str, quote: str) -> str:
    return f"{CURRENCIES[base]['flag']}{CURRENCIES[quote]['flag']}"


def all_pairs() -> list[tuple[str, str]]:
    return list(PAIR_UNIVERSE)
