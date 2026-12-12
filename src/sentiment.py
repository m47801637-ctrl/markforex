"""Sentiment engine.

Two engines ship with the dashboard:

1. ``rule_score`` - a macro lexicon (hawkish / dovish phrase weights) blended
   with VADER's general polarity. Zero cost, fully offline, deterministic.
2. ``llm_available`` / ``llm_classify`` - an optional OpenAI- or Gemini-backed
   classifier. Only used when the user ticks the box in the sidebar and an API
   key is present in the environment.

Convention
----------
A score of +1 means "maximally bullish for the currency of the central bank in
question" (hawkish, hot inflation, strong growth). -1 is the mirror image.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field

from src.config import (
    CATEGORY_LABELS,
    CATEGORY_RULES,
    CURRENCIES,
    CURRENCY_TERMS,
    DOVISH,
    HAWKISH,
    HIGH_IMPACT_CATEGORIES,
)

# ---------------------------------------------------------------------------
# VADER (optional dependency at runtime, imported defensively)
# ---------------------------------------------------------------------------
_VADER = None
_VADER_TRIED = False


def _vader():
    global _VADER, _VADER_TRIED
    if not _VADER_TRIED:
        _VADER_TRIED = True
        try:  # pragma: no cover - depends on the local environment
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

            _VADER = SentimentIntensityAnalyzer()
        except Exception:
            _VADER = None
    return _VADER


def _vader_polarity(text: str) -> float:
    analyzer = _vader()
    if analyzer is None:
        return 0.0
    try:
        return float(analyzer.polarity_scores(text)["compound"])
    except Exception:
        return 0.0


# ---------------------------------------------------------------------------
# Lexicon matching
# ---------------------------------------------------------------------------
def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _phrase_hits(text: str, lexicon: dict[str, float]) -> tuple[float, list[str]]:
    """Sum lexicon weights, matching the longest phrases first.

    Matched spans are blanked out so "job gains" is not also counted as
    "gains", which would double-count the same words.
    """
    work = text.lower()
    total = 0.0
    hits: list[str] = []
    for phrase in sorted(lexicon, key=len, reverse=True):
        pattern = re.escape(phrase)
        if phrase[0].isalnum():
            pattern = r"\b" + pattern
        if phrase[-1].isalnum():
            pattern = pattern + r"\b"
        work, count = re.subn(pattern, lambda m: "\u0000" * len(m.group(0)), work)
        if count:
            total += lexicon[phrase] * min(count, 2)
            hits.append(phrase)
    return total, hits


@dataclass
class RuleReading:
    score: float
    hawkish_hits: list[str] = field(default_factory=list)
    dovish_hits: list[str] = field(default_factory=list)
    vader: float = 0.0


def rule_score(text: str, include_vader: bool = True) -> RuleReading:
    """Blend the macro lexicon (85%) with VADER polarity (15%)."""
    hawk, hawk_hits = _phrase_hits(text, HAWKISH)
    dove, dove_hits = _phrase_hits(text, DOVISH)
    if hawk == 0.0 and dove == 0.0:
        vader = _vader_polarity(text) if include_vader else 0.0
        return RuleReading(score=_clamp(0.15 * vader), vader=vader)

    raw = (hawk - dove) / max(hawk + dove, 1.0)
    raw = math.tanh(1.5 * raw)
    vader = _vader_polarity(text) if include_vader else 0.0
    score = _clamp(0.85 * raw + 0.15 * vader)
    return RuleReading(score=score, hawkish_hits=hawk_hits, dovish_hits=dove_hits, vader=vader)


# ---------------------------------------------------------------------------
# Category / impact / currency tagging
# ---------------------------------------------------------------------------
# Compile once: bare substring matching would read "ppi" inside "shipping".
_CATEGORY_PATTERNS: list[tuple[str, list[re.Pattern]]] = [
    (
        category,
        [re.compile(r"(?<![a-z0-9])" + re.escape(k.strip()) + r"(?![a-z0-9])") for k in keywords],
    )
    for category, keywords in CATEGORY_RULES
]


def classify_category(text: str) -> str:
    lowered = text.lower()
    for category, patterns in _CATEGORY_PATTERNS:
        for pattern in patterns:
            if pattern.search(lowered):
                return category
    return "other"


def classify_impact(category: str) -> str:
    return "High" if category in HIGH_IMPACT_CATEGORIES else "Medium"


PAIR_PATTERN = re.compile(r"\b([A-Z]{3})\s*[/\-]\s*([A-Z]{3})\b")


def tag_currencies(text: str, default_ccy: str | None = None) -> dict[str, float]:
    """Return ``{currency: multiplier}`` for the currency leg(s) a story hits.

    A quoted pair ("USD/JPY tumbles") moves both legs in opposite directions,
    so the base gets +1 and the quote -1. Otherwise every currency mentioned
    shares the reading, and we fall back to the source's home currency.
    """
    for base, quote in PAIR_PATTERN.findall(text):
        if base in CURRENCIES and quote in CURRENCIES and base != quote:
            return {base: 1.0, quote: -1.0}

    lowered = text.lower()
    found: list[str] = []
    for code, terms in CURRENCY_TERMS.items():
        for term in terms:
            pattern = r"\b" + re.escape(term) + r"\b"
            if re.search(pattern, lowered):
                found.append(code)
                break

    if found:
        return {code: 1.0 for code in found[:3]}
    if default_ccy:
        return {default_ccy: 1.0}
    return {}


# ---------------------------------------------------------------------------
# "Why this matters for swing traders"
# ---------------------------------------------------------------------------
_WHY: dict[str, dict[str, str]] = {
    "rate": {
        "bull": "{bank} is leaning hawkish, so the {ccy} rate differential keeps widening in its favour — the classic multi-week tailwind for {ccy} longs.",
        "bear": "{bank} turning dovish erodes {ccy} carry appeal; expect a grind lower over the next 1-3 weeks rather than a single-day spike.",
        "flat": "{bank} left policy unchanged, so {ccy} will stay range-bound until the rate path or forward guidance is repriced.",
    },
    "inflation": {
        "bull": "Hotter than expected prices argue for a longer hold or a hike, lifting real yields — a durable bid for {ccy} on a 1-2 week horizon.",
        "bear": "Cooling inflation gives {bank} room to ease, which compresses {ccy} real yields — a bearish input for swing positions.",
        "flat": "Inflation is broadly in line; the data does not change the rate path, so keep positioning light on {ccy}.",
    },
    "employment": {
        "bull": "A tight labour market keeps {bank} hawkish and supports {ccy}; payroll strength tends to hold for weeks, not hours.",
        "bear": "Labour market cracks raise the odds of faster {bank} easing — argues for {ccy} shorts while the trend is fresh.",
        "flat": "Jobs data was neutral; wait for the next payrolls print before adding directional {ccy} risk.",
    },
    "growth": {
        "bull": "Better growth widens the growth differential and pulls capital into {ccy}; swing trends built on GDP revisions usually persist for weeks.",
        "bear": "Weak growth invites {bank} stimulus and hurts risk appetite — a persistent headwind for {ccy}.",
        "flat": "Growth is muddling along; it neither confirms nor denies the prevailing {ccy} trend.",
    },
    "trade": {
        "bull": "A narrowing deficit or a trade deal is a structural positive for {ccy} that unfolds over weeks, not sessions.",
        "bear": "Widening deficits and tariff escalation undermine {ccy} via terms-of-trade and capital-flow channels — a slow-burn negative.",
        "flat": "Trade flows are balanced; treat this as background colour rather than a swing signal.",
    },
    "geopolitics": {
        "bull": "Safe-haven and terms-of-trade flows are supporting {ccy}; geopolitical premia decay slowly, so the bias can last weeks.",
        "bear": "Geopolitical stress is a persistent drag on {ccy}; risk-off episodes tend to cluster, so size positions defensively.",
        "flat": "Geopolitical risk is elevated but not yet decisive for {ccy}; monitor escalation before committing.",
    },
    "activity": {
        "bull": "Firmer activity supports the {bank} hawkish case and {ccy} carry — a medium-impact confirmation of the macro trend.",
        "bear": "Soft activity data reinforces the {ccy} easing narrative, a medium-impact confirmation for shorts.",
        "flat": "Activity data was mixed, so it is confirmation-neutral for {ccy}.",
    },
    "speech": {
        "bull": "{bank} commentary is tilting hawkish; forward guidance moves the curve for weeks, so treat it as a trend input.",
        "bear": "{bank} commentary is tilting dovish; guidance changes often front-run the actual policy move by weeks.",
        "flat": "{bank} commentary added little new information — no reason to change a swing bias on {ccy}.",
    },
    "other": {
        "bull": "Supports the {ccy} macro story, but check it against the primary trend before acting.",
        "bear": "Weighs on the {ccy} macro story, but confirm with daily and weekly trend before acting.",
        "flat": "Limited swing-trading relevance for {ccy}; monitor for follow-through.",
    },
}


def why_it_matters(category: str, score: float, ccy: str) -> str:
    meta = CURRENCIES.get(ccy, {})
    bucket = "bull" if score >= 0.2 else "bear" if score <= -0.2 else "flat"
    template = _WHY.get(category, _WHY["other"])[bucket]
    return template.format(
        ccy=ccy,
        bank=meta.get("bank_short", "the central bank"),
        region=meta.get("region", ccy),
    )


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, "Other")


# ---------------------------------------------------------------------------
# Optional LLM classification
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a senior FX macro strategist running a swing-trading (days to weeks) book. "
    "Classify each headline for the currency it affects. Direction is from that currency's "
    "point of view: hawkish policy, hot inflation, strong growth/employment, safe-haven demand "
    "and narrowing trade deficits are BULLISH (+1); dovish policy, cooling inflation, weak "
    "growth, rising unemployment, widening deficits and risk-off damage are BEARISH (-1). "
    "Ignore intraday noise. Respond with strict JSON only."
)

_LLM_SCHEMA = (
    'Return exactly: {"items":[{"id":1,"currency":"USD","direction":0.7,'
    '"impact":"High","category":"rate","why":"one or two sentences on why this matters for '
    'swing traders"}]} . currency must be one of USD,INR,EUR,GBP,JPY,AUD,CAD. '
    "direction is a float in [-1,1]. impact is High or Medium. category is one of "
    "rate,inflation,employment,growth,trade,geopolitics,activity,speech,other."
)


def llm_available() -> tuple[bool, str]:
    if os.getenv("OPENAI_API_KEY"):
        return True, f"OpenAI ({os.getenv('OPENAI_MODEL', 'gpt-4o-mini')})"
    if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
        return True, f"Gemini ({os.getenv('GEMINI_MODEL', 'gemini-2.0-flash')})"
    return False, "No LLM key configured"


def _build_user_prompt(headlines: list[str]) -> str:
    numbered = "\n".join(f"{i + 1}. {h}" for i, h in enumerate(headlines))
    return f"{_LLM_SCHEMA}\n\nHeadlines:\n{numbered}"


def _post_openai(headlines: list[str], timeout: int) -> dict:
    import requests

    key = os.environ["OPENAI_API_KEY"]
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = requests.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(headlines)},
            ],
        },
        timeout=timeout,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def _post_gemini(headlines: list[str], timeout: int) -> dict:
    import requests

    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": key},
        json={
            "contents": [
                {"parts": [{"text": SYSTEM_PROMPT + "\n\n" + _build_user_prompt(headlines)}]}
            ],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        },
        timeout=timeout,
    )
    response.raise_for_status()
    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def llm_classify(headlines: list[str], timeout: int = 60) -> tuple[dict[int, dict], str | None]:
    """Classify headlines in one request.

    Returns ``(mapping, error)`` where mapping keys are 0-based headline
    indexes. On any failure the mapping is empty and ``error`` explains why, so
    the caller can fall back to the offline engine without crashing.
    """
    if not headlines:
        return {}, None
    use_openai = bool(os.getenv("OPENAI_API_KEY"))
    try:
        payload = _post_openai(headlines, timeout) if use_openai else _post_gemini(headlines, timeout)
    except Exception as exc:  # network, auth, quota, malformed JSON
        return {}, f"LLM classification failed: {type(exc).__name__}: {exc}"

    results: dict[int, dict] = {}
    for entry in payload.get("items", []) if isinstance(payload, dict) else []:
        try:
            index = int(entry.get("id")) - 1
        except (TypeError, ValueError):
            continue
        currency = str(entry.get("currency", "")).upper()
        if index < 0 or index >= len(headlines) or currency not in CURRENCIES:
            continue
        try:
            direction = _clamp(float(entry.get("direction", 0.0)))
        except (TypeError, ValueError):
            direction = 0.0
        impact = "High" if str(entry.get("impact", "Medium")).lower().startswith("high") else "Medium"
        results[index] = {
            "currency": currency,
            "direction": direction,
            "impact": impact,
            "category": str(entry.get("category", "other")).lower(),
            "why": str(entry.get("why", "")).strip(),
        }
    if not results:
        return {}, "LLM returned no usable classifications."
    return results, None
