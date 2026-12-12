"""Currency strength aggregation.

Turns filtered macro headlines into a bounded -100..+100 swing score per
currency using three ideas that matter for multi-day positioning:

* **Recency decay** - a 7-day half-life, so a policy decision from last week
  still matters but yesterday's print dominates.
* **Impact weighting** - rate decisions / CPI / payrolls count far more than a
  PMI or a passing comment.
* **Evidence confidence** - a single headline can never scream "STRONG BULLISH";
  the score is damped when the sample is thin.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from src.config import (
    BADGE_MILD,
    BADGE_STRONG,
    CONFIDENCE_SCALE,
    CURRENCIES,
    CURRENCY_CODES,
    DECAY_HALF_LIFE_DAYS,
    GLOBAL_SQUASH,
    PAIR_MILD,
    PAIR_STRONG,
    PAIR_UNIVERSE,
)
from src.news import NewsItem


def decay_weight(age_days: float, half_life: float = DECAY_HALF_LIFE_DAYS) -> float:
    return 0.5 ** (max(0.0, age_days) / half_life)


@dataclass
class CurrencyScore:
    code: str
    score: float = 0.0
    n_items: int = 0
    n_high: int = 0
    raw_mean: float = 0.0
    confidence: float = 0.0
    drivers: list[tuple[NewsItem, float]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return CURRENCIES[self.code]["name"]

    @property
    def flag(self) -> str:
        return CURRENCIES[self.code]["flag"]

    @property
    def bank(self) -> str:
        return CURRENCIES[self.code]["bank_short"]

    @property
    def badge(self) -> str:
        if self.score >= BADGE_STRONG:
            return "STRONG BULLISH"
        if self.score >= BADGE_MILD:
            return "BULLISH"
        if self.score <= -BADGE_STRONG:
            return "STRONG BEARISH"
        if self.score <= -BADGE_MILD:
            return "BEARISH"
        return "NEUTRAL"

    @property
    def direction(self) -> int:
        return 1 if self.score >= BADGE_MILD else -1 if self.score <= -BADGE_MILD else 0


def score_currencies(items: list[NewsItem], lookback_days: int = 14) -> dict[str, CurrencyScore]:
    buckets: dict[str, list[tuple[NewsItem, float, float]]] = {code: [] for code in CURRENCY_CODES}

    for item in items:
        if item.age_days > lookback_days:
            continue
        weight = decay_weight(item.age_days) * item.impact_weight
        for code, sentiment in item.sentiments.items():
            if code in buckets:
                buckets[code].append((item, sentiment, weight))

    results: dict[str, CurrencyScore] = {}
    for code, rows in buckets.items():
        if not rows:
            results[code] = CurrencyScore(code=code)
            continue

        total_weight = sum(w for _, _, w in rows)
        numerator = sum(w * s for _, s, w in rows)
        raw_mean = numerator / total_weight if total_weight else 0.0
        confidence = 1.0 - math.exp(-total_weight / CONFIDENCE_SCALE)
        damp = 0.45 + 0.55 * confidence
        score = 100.0 * math.tanh(GLOBAL_SQUASH * raw_mean) * damp

        contributions = sorted(
            ((item, w * s) for item, s, w in rows), key=lambda pair: abs(pair[1]), reverse=True
        )
        results[code] = CurrencyScore(
            code=code,
            score=round(score, 1),
            n_items=len(rows),
            n_high=sum(1 for item, _, _ in rows if item.impact == "High"),
            raw_mean=round(raw_mean, 3),
            confidence=round(confidence, 2),
            drivers=contributions[:3],
        )
    return results


@dataclass
class PairBias:
    base: str
    quote: str
    fund_score: float

    @property
    def label(self) -> str:
        if self.fund_score >= PAIR_STRONG:
            return "STRONG LONG"
        if self.fund_score >= PAIR_MILD:
            return "LONG"
        if self.fund_score <= -PAIR_STRONG:
            return "STRONG SHORT"
        if self.fund_score <= -PAIR_MILD:
            return "SHORT"
        return "NEUTRAL"

    @property
    def direction(self) -> int:
        if self.fund_score >= PAIR_MILD:
            return 1
        if self.fund_score <= -PAIR_MILD:
            return -1
        return 0

    @property
    def name(self) -> str:
        return f"{self.base}/{self.quote}"


def pair_biases(scores: dict[str, CurrencyScore]) -> list[PairBias]:
    """Every pair in market quoting convention, scored as base - quote."""
    out: list[PairBias] = []
    for base, quote in PAIR_UNIVERSE:
        raw = (scores[base].score - scores[quote].score) / 2.0  # both are -100..100
        out.append(PairBias(base=base, quote=quote, fund_score=round(raw, 1)))
    out.sort(key=lambda p: abs(p.fund_score), reverse=True)
    return out
