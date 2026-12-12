"""News ingestion and macro filtering.

Live mode pulls free RSS feeds (central banks + FX newswires) with
``feedparser``. Demo mode ships a curated, dated mock dataset so the dashboard
is fully usable with no network and no API keys.

The key discipline here is *filtering*: a headline only becomes a scored
NewsItem if it maps onto one of the swing-relevant macro categories. Everything
else is counted as filtered noise and never touches a sentiment score.
"""

from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from src.config import IMPACT_WEIGHTS, RSS_SOURCES
from src.sentiment import (
    classify_category,
    classify_impact,
    llm_classify,
    rule_score,
    tag_currencies,
    why_it_matters,
)

MAX_ITEM_AGE_DAYS = 30


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class RawNews:
    headline: str
    source: str
    published: datetime
    url: str = ""
    default_ccy: str | None = None
    curated: float | None = None  # demo-only fallback label


@dataclass
class NewsItem:
    headline: str
    source: str
    published: datetime
    url: str
    category: str
    impact: str
    sentiments: dict[str, float]
    summary: str
    engine: str  # "lexicon", "llm", "demo-curated"
    drivers: list[str] = field(default_factory=list)

    @property
    def impact_weight(self) -> float:
        return IMPACT_WEIGHTS.get(self.impact, 0.55)

    @property
    def primary_currency(self) -> str:
        return max(self.sentiments, key=lambda c: abs(self.sentiments[c])) if self.sentiments else "GLOBAL"

    @property
    def age_days(self) -> float:
        return max(0.0, (datetime.now(timezone.utc) - self.published).total_seconds() / 86400.0)

    @property
    def sentiment(self) -> float:
        """Signed reading for the primary currency."""
        return self.sentiments.get(self.primary_currency, 0.0)


@dataclass
class NewsHealth:
    mode: str
    sources_ok: int = 0
    sources_failed: int = 0
    fetched: int = 0
    filtered: int = 0
    errors: list[str] = field(default_factory=list)
    engine: str = "lexicon"


# ---------------------------------------------------------------------------
# Live RSS
# ---------------------------------------------------------------------------
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", text or "")).strip()


def _entry_datetime(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        value = getattr(entry, key, None) or (entry.get(key) if hasattr(entry, "get") else None)
        if value:
            try:
                return datetime(*value[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                continue
    return None


def _fetch_one(source: dict, timeout: int) -> tuple[str, list[RawNews], str | None]:
    try:
        import feedparser
    except ImportError:
        return source["name"], [], "feedparser is not installed"

    try:
        parsed = feedparser.parse(source["url"], request_headers={"User-Agent": "Mozilla/5.0 FXSwingDesk/1.0"})
    except Exception as exc:  # noqa: BLE001 - we report, never raise
        return source["name"], [], f"{type(exc).__name__}: {exc}"

    if getattr(parsed, "bozo", 0) and not parsed.entries:
        reason = getattr(parsed, "bozo_exception", "unreachable or not a feed")
        return source["name"], [], f"unavailable ({reason})"

    if not parsed.entries:
        return source["name"], [], "feed returned no entries"

    items: list[RawNews] = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_ITEM_AGE_DAYS)
    for entry in parsed.entries:
        headline = _clean(entry.get("title", ""))
        if len(headline) < 18:
            continue
        published = _entry_datetime(entry) or datetime.now(timezone.utc)
        if published < cutoff:
            continue
        items.append(
            RawNews(
                headline=headline,
                source=source["name"],
                published=published,
                url=entry.get("link", ""),
                default_ccy=source.get("default_ccy"),
            )
        )
    return source["name"], items, None


def fetch_live_news(timeout: int = 10) -> tuple[list[RawNews], NewsHealth]:
    health = NewsHealth(mode="Live RSS")
    raw: list[RawNews] = []

    with ThreadPoolExecutor(max_workers=min(6, len(RSS_SOURCES))) as pool:
        futures = {pool.submit(_fetch_one, source, timeout): source for source in RSS_SOURCES}
        for future in as_completed(futures):
            name, items, error = future.result()
            if error:
                health.sources_failed += 1
                health.errors.append(f"{name}: {error}")
            else:
                health.sources_ok += 1
                raw.extend(items)

    # De-duplicate syndicated headlines across wires.
    seen: set[str] = set()
    deduped: list[RawNews] = []
    for item in sorted(raw, key=lambda r: r.published, reverse=True):
        key = re.sub(r"[^a-z0-9]", "", item.headline.lower())[:90]
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)

    health.fetched = len(deduped)
    return deduped, health


# ---------------------------------------------------------------------------
# Demo dataset (curated macro narrative, dates relative to "today")
# ---------------------------------------------------------------------------
_DEMO_ROWS: list[dict] = [
    {
        "headline": "Fed holds rates at 4.25%-4.50%, signals only two cuts through 2027 as inflation stays sticky",
        "source": "Federal Reserve", "days_ago": 1.2, "ccy": "USD", "curated": 0.72,
    },
    {
        "headline": "US CPI rises 3.1% y/y with core inflation above forecasts for a third straight month",
        "source": "CNBC Economy", "days_ago": 3.4, "ccy": "USD", "curated": 0.68,
    },
    {
        "headline": "US nonfarm payrolls beat at 245k, unemployment steady at 4.1%",
        "source": "CNBC Economy", "days_ago": 6.1, "ccy": "USD", "curated": 0.61,
    },
    {
        "headline": "US Q3 GDP revised up to 2.6% as consumer spending stays resilient",
        "source": "Yahoo Finance", "days_ago": 9.3, "ccy": "USD", "curated": 0.48,
    },
    {
        "headline": "Powell: policy needs to stay restrictive until disinflation is durable",
        "source": "Federal Reserve", "days_ago": 4.5, "ccy": "USD", "curated": 0.55,
    },
    {
        "headline": "US trade deficit narrows as exports hit record; tariff escalation with EU continues",
        "source": "Yahoo Finance", "days_ago": 11.2, "ccy": "USD", "curated": 0.3,
    },
    {
        "headline": "BoJ keeps rates at 0.75% but signals patience; Ueda downplays yen weakness",
        "source": "Bank of Japan", "days_ago": 2.2, "ccy": "JPY", "curated": -0.66,
    },
    {
        "headline": "Japan core CPI cools to 2.1%, below the BoJ's projected path",
        "source": "Bank of Japan", "days_ago": 7.4, "ccy": "JPY", "curated": -0.5,
    },
    {
        "headline": "Japan Q3 GDP contracts 0.4% as exports slump",
        "source": "Yahoo Finance", "days_ago": 10.5, "ccy": "JPY", "curated": -0.6,
    },
    {
        "headline": "BoJ governor hints the next rate hike may be delayed until late 2027",
        "source": "Bank of Japan", "days_ago": 5.0, "ccy": "JPY", "curated": -0.7,
    },
    {
        "headline": "RBI cuts repo rate by 25bps to 5.25%, flags growth concerns",
        "source": "Reserve Bank of India", "days_ago": 3.0, "ccy": "INR", "curated": -0.62,
    },
    {
        "headline": "India CPI eases to 3.4%, the lowest in 14 months",
        "source": "Reserve Bank of India", "days_ago": 8.2, "ccy": "INR", "curated": -0.45,
    },
    {
        "headline": "India trade deficit widens as oil imports surge",
        "source": "Investing.com", "days_ago": 12.0, "ccy": "INR", "curated": -0.5,
    },
    {
        "headline": "RBI signals tolerance for a gradual rupee depreciation to support exports",
        "source": "Reserve Bank of India", "days_ago": 4.8, "ccy": "INR", "curated": -0.4,
    },
    {
        "headline": "ECB cuts deposit rate to 1.75%, Lagarde warns of downside growth risks",
        "source": "ECB", "days_ago": 2.6, "ccy": "EUR", "curated": -0.58,
    },
    {
        "headline": "Eurozone CPI falls to 1.9%, below the ECB's 2% target",
        "source": "ECB", "days_ago": 6.4, "ccy": "EUR", "curated": -0.45,
    },
    {
        "headline": "Eurozone Q3 GDP grows 0.3% q/q, beating forecasts on services strength",
        "source": "Investing.com", "days_ago": 9.0, "ccy": "EUR", "curated": 0.4,
    },
    {
        "headline": "ECB's Schnabel: no rush to cut further while services inflation persists",
        "source": "ECB", "days_ago": 4.1, "ccy": "EUR", "curated": 0.45,
    },
    {
        "headline": "BoE holds Bank Rate at 3.75% in a split vote as services inflation stays sticky",
        "source": "Bank of England", "days_ago": 3.2, "ccy": "GBP", "curated": 0.55,
    },
    {
        "headline": "UK CPI holds at 3.2%, well above the BoE's 2% target",
        "source": "Bank of England", "days_ago": 7.1, "ccy": "GBP", "curated": 0.5,
    },
    {
        "headline": "UK wage growth slows to 4.4% while unemployment rises to 4.9%",
        "source": "Investing.com", "days_ago": 10.2, "ccy": "GBP", "curated": -0.4,
    },
    {
        "headline": "RBA holds cash rate at 3.10%, flags softer Chinese demand for Australian exports",
        "source": "Reserve Bank of Australia", "days_ago": 5.4, "ccy": "AUD", "curated": -0.2,
    },
    {
        "headline": "Australia Q3 CPI at 2.8%, comfortably inside the RBA target band",
        "source": "Reserve Bank of Australia", "days_ago": 8.6, "ccy": "AUD", "curated": -0.1,
    },
    {
        "headline": "Canada CPI drops to 1.6%, BoC signals further easing is likely",
        "source": "Bank of Canada", "days_ago": 4.3, "ccy": "CAD", "curated": -0.62,
    },
    {
        "headline": "BoC cuts overnight rate to 2.00%, citing tariff uncertainty",
        "source": "Bank of Canada", "days_ago": 11.0, "ccy": "CAD", "curated": -0.58,
    },
    {
        "headline": "Canada GDP flat in Q3 as manufacturing weakens",
        "source": "Bank of Canada", "days_ago": 9.6, "ccy": "CAD", "curated": -0.45,
    },
    {
        "headline": "OPEC+ supply glut pushes crude to a four-year low, weighing on the loonie",
        "source": "Yahoo Finance", "days_ago": 6.0, "ccy": "CAD", "curated": -0.4,
    },
    {
        "headline": "Middle East shipping disruption lifts safe-haven demand for the dollar and yen",
        "source": "Investing.com", "days_ago": 2.0, "ccy": "USD", "curated": 0.35,
    },
    {
        "headline": "ECB and BoJ rate path divergence drives EUR/JPY to a three-year high",
        "source": "FXStreet", "days_ago": 1.6, "ccy": "EUR", "curated": 0.3,
    },
    {
        "headline": "EUR/USD slips below 1.0800 as the dollar strengthens on yield advantage",
        "source": "FXStreet", "days_ago": 3.8, "ccy": "USD", "curated": 0.4,
    },
]


def demo_news() -> tuple[list[RawNews], NewsHealth]:
    now = datetime.now(timezone.utc)
    items = [
        RawNews(
            headline=row["headline"],
            source=row["source"],
            published=now - timedelta(days=row["days_ago"]),
            url="",
            default_ccy=row["ccy"],
            curated=row["curated"],
        )
        for row in _DEMO_ROWS
    ]
    health = NewsHealth(mode="Demo / mock data", sources_ok=1, fetched=len(items), engine="lexicon + curated demo labels")
    return items, health


# ---------------------------------------------------------------------------
# Analysis pipeline
# ---------------------------------------------------------------------------
def analyze(raw_items: list[RawNews], health: NewsHealth, use_llm: bool = False) -> list[NewsItem]:
    """Filter to swing-relevant macro items and attach sentiment + summary."""
    candidates: list[tuple[RawNews, str, str]] = []
    for raw in raw_items:
        category = classify_category(f"{raw.headline} {raw.source}")
        if category == "other":
            health.filtered += 1
            continue
        candidates.append((raw, category, classify_impact(category)))

    llm_results: dict[int, dict] = {}
    if use_llm and candidates:
        llm_results, error = llm_classify([c[0].headline for c in candidates])
        if error:
            health.errors.append(error)
        else:
            health.engine = "LLM classifier"

    analyzed: list[NewsItem] = []
    for index, (raw, category, impact) in enumerate(candidates):
        llm = llm_results.get(index)
        if llm:
            sentiments = {llm["currency"]: llm["direction"]}
            item_category = llm["category"] if llm["category"] in _KNOWN_CATEGORIES else category
            item_impact = llm["impact"]
            summary = llm["why"] or why_it_matters(item_category, llm["direction"], llm["currency"])
            engine = "llm"
            drivers: list[str] = []
        else:
            reading = rule_score(raw.headline)
            score = reading.score
            engine = "lexicon"
            # Demo rows carry a curated label used only when the lexicon is
            # silent, so the mock narrative stays coherent offline.
            if raw.curated is not None and abs(score) < 0.12:
                score = raw.curated
                engine = "demo-curated"
            sentiments = {ccy: score * mult for ccy, mult in tag_currencies(raw.headline, raw.default_ccy).items()}
            item_category, item_impact = category, impact
            primary = max(sentiments, key=lambda c: abs(sentiments[c])) if sentiments else (raw.default_ccy or "USD")
            summary = why_it_matters(item_category, score, primary)
            drivers = (reading.hawkish_hits + reading.dovish_hits)[:4]

        if not sentiments:
            health.filtered += 1
            continue

        analyzed.append(
            NewsItem(
                headline=raw.headline,
                source=raw.source,
                published=raw.published,
                url=raw.url,
                category=item_category,
                impact=item_impact,
                sentiments=sentiments,
                summary=summary,
                engine=engine,
                drivers=drivers,
            )
        )

    analyzed.sort(key=lambda i: i.published, reverse=True)
    return analyzed


_KNOWN_CATEGORIES = {"rate", "inflation", "employment", "growth", "trade", "geopolitics", "activity", "speech", "other"}


def load_news(demo: bool = True, use_llm: bool = False) -> tuple[list[NewsItem], NewsHealth]:
    """Single entry point used by the app."""
    if demo:
        raw, health = demo_news()
    else:
        raw, health = fetch_live_news()
    items = analyze(raw, health, use_llm=use_llm)
    if demo and not health.engine.startswith("LLM"):
        health.engine = "Lexicon + VADER"
    return items, health
