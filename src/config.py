"""Central configuration for the FX Swing Desk dashboard.

Everything that a desk analyst would want to tune lives here: the FX universe,
the macro lexicon used by the sentiment engine, the impact rules that filter
intraday noise, and the free RSS sources.
"""

from __future__ import annotations

APP_TITLE = "FX Swing Desk"
APP_TAGLINE = "Fundamental sentiment & daily / weekly technical confluence for swing traders"

# ---------------------------------------------------------------------------
# FX universe
# ---------------------------------------------------------------------------
# Display order is deliberate: the two "domestic" legs first, then the majors.
CURRENCIES: dict[str, dict] = {
    "USD": {
        "name": "US Dollar",
        "flag": "🇺🇸",
        "bank": "Federal Reserve",
        "bank_short": "Fed",
        "region": "the United States",
    },
    "INR": {
        "name": "Indian Rupee",
        "flag": "🇮🇳",
        "bank": "Reserve Bank of India",
        "bank_short": "RBI",
        "region": "India",
    },
    "EUR": {
        "name": "Euro",
        "flag": "🇪🇺",
        "bank": "European Central Bank",
        "bank_short": "ECB",
        "region": "the euro area",
    },
    "GBP": {
        "name": "British Pound",
        "flag": "🇬🇧",
        "bank": "Bank of England",
        "bank_short": "BoE",
        "region": "the United Kingdom",
    },
    "JPY": {
        "name": "Japanese Yen",
        "flag": "🇯🇵",
        "bank": "Bank of Japan",
        "bank_short": "BoJ",
        "region": "Japan",
    },
    "AUD": {
        "name": "Australian Dollar",
        "flag": "🇦🇺",
        "bank": "Reserve Bank of Australia",
        "bank_short": "RBA",
        "region": "Australia",
    },
    "CAD": {
        "name": "Canadian Dollar",
        "flag": "🇨🇦",
        "bank": "Bank of Canada",
        "bank_short": "BoC",
        "region": "Canada",
    },
}

CURRENCY_CODES: list[str] = list(CURRENCIES)

# Yahoo Finance "USD leg" for every non-USD currency.
# mode="usd_per_unit"  -> the symbol already quotes USD per 1 unit of the currency
# mode="units_per_usd"  -> the symbol quotes units of the currency per 1 USD (needs 1/x)
USD_LEG_SYMBOLS: dict[str, tuple[str, str]] = {
    "EUR": ("EURUSD=X", "usd_per_unit"),
    "GBP": ("GBPUSD=X", "usd_per_unit"),
    "AUD": ("AUDUSD=X", "usd_per_unit"),
    "JPY": ("USDJPY=X", "units_per_usd"),
    "CAD": ("USDCAD=X", "units_per_usd"),
    "INR": ("USDINR=X", "units_per_usd"),
}

# Shown when live data is unavailable; keeps the demo narrative coherent.
DEMO_PROFILE: dict[str, dict] = {
    "EUR": {"start": 1.0850, "annual_drift": -0.030, "daily_vol": 0.0042, "seed": 11},
    "GBP": {"start": 1.2720, "annual_drift": 0.020, "daily_vol": 0.0045, "seed": 23},
    "AUD": {"start": 0.6580, "annual_drift": -0.020, "daily_vol": 0.0055, "seed": 37},
    "JPY": {"start": 1 / 152.0, "annual_drift": -0.038, "daily_vol": 0.0050, "seed": 41},
    "CAD": {"start": 1 / 1.3650, "annual_drift": -0.022, "daily_vol": 0.0040, "seed": 53},
    "INR": {"start": 1 / 85.50, "annual_drift": -0.035, "daily_vol": 0.0022, "seed": 67},
}

DEMO_BARS = 780

# Pairs in market quoting convention, not alphabetical order:
# USD is the quote currency vs EUR/GBP/AUD, the base vs JPY/CAD/INR, and INR is
# always quoted. This keeps the scanner readable to an actual FX trader.
PAIR_UNIVERSE: list[tuple[str, str]] = [
    ("EUR", "USD"), ("GBP", "USD"), ("AUD", "USD"),
    ("USD", "JPY"), ("USD", "CAD"), ("USD", "INR"),
    ("EUR", "GBP"), ("EUR", "JPY"), ("EUR", "AUD"), ("EUR", "CAD"), ("EUR", "INR"),
    ("GBP", "JPY"), ("GBP", "AUD"), ("GBP", "CAD"), ("GBP", "INR"),
    ("AUD", "JPY"), ("AUD", "CAD"), ("AUD", "INR"),
    ("CAD", "JPY"), ("CAD", "INR"),
    ("JPY", "INR"),
]

# ---------------------------------------------------------------------------
# News relevance rules
# ---------------------------------------------------------------------------
# Only these categories are displayed. Anything else is treated as intraday
# noise / non-macro chatter and filtered out before it can touch a score.
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "rate",
        (
            "rate decision", "interest rate", "monetary policy", "fomc", "mpc ",
            "rate hike", "rate cut", "hikes rates", "cuts rates", "holds rates",
            "holds rate", "basis points", "bps", "policy statement", "quantitative",
            "repo rate", "bank rate", "cash rate", "deposit rate", "overnight rate",
            "tightening", "easing cycle", "rate path", "dot plot", "forward guidance",
        ),
    ),
    (
        "inflation",
        (
            "cpi", "ppi", "pce", "inflation", "price index", "deflation",
            "disinflation", "core prices", "consumer prices", "producer prices",
            "wage growth", "services inflation",
        ),
    ),
    (
        "employment",
        (
            "nonfarm", "non-farm", "nfp", "payroll", "unemployment", "jobless",
            "jobs report", "labour market", "labor market", "job gains", "adp",
            "hiring", "workforce",
        ),
    ),
    (
        "growth",
        (
            "gdp", "gross domestic", "recession", "growth forecast", "economic growth",
            "contraction", "expansion",
        ),
    ),
    (
        "trade",
        (
            "trade balance", "trade deficit", "trade surplus", "current account",
            "exports", "imports", "tariff", "customs duty", "trade war",
        ),
    ),
    (
        "geopolitics",
        (
            "sanctions", "geopolit", "conflict", "war", "military", "election",
            "opec", "oil supply", "shipping", "strait", "crisis", "escalation",
            "safe-haven", "safe haven", "risk-off",
        ),
    ),
    (
        "activity",
        (
            "pmi", "retail sales", "industrial production", "manufacturing",
            "services sector", "consumer confidence", "business confidence",
            "durable goods", "housing",
        ),
    ),
    (
        "speech",
        (
            "speech", "says", "said", "warns", "signals", "hints", "testimony",
            "remarks", "comments", "interview", "minutes",
        ),
    ),
]

CATEGORY_LABELS: dict[str, str] = {
    "rate": "Rate decision / policy",
    "inflation": "Inflation",
    "employment": "Employment",
    "growth": "GDP / growth",
    "trade": "Trade balance",
    "geopolitics": "Geopolitics",
    "activity": "Activity / PMI",
    "speech": "Policy commentary",
    "other": "Other",
}

# Categories that genuinely reprice a currency over days-to-weeks.
HIGH_IMPACT_CATEGORIES = frozenset(
    {"rate", "inflation", "employment", "growth", "trade", "geopolitics"}
)

IMPACT_WEIGHTS: dict[str, float] = {"High": 1.0, "Medium": 0.55}

# Currency tagging vocabulary (matched on word boundaries).
CURRENCY_TERMS: dict[str, tuple[str, ...]] = {
    "USD": (
        "usd", "dollar", "greenback", "fed", "federal reserve", "fomc", "powell",
        "u.s.", "us economy", "american", "treasury", "washington", "wall street",
    ),
    "INR": (
        "inr", "rupee", "rbi", "india", "indian", "mumbai", "sensex", "nifty",
        "new delhi",
    ),
    "EUR": (
        "eur", "euro", "ecb", "eurozone", "euro area", "lagarde", "germany",
        "german", "france", "french", "italy", "italian", "spain", "brussels",
        "bundesbank",
    ),
    "GBP": (
        "gbp", "pound", "sterling", "boe", "bank of england", "bailey", "uk",
        "britain", "british", "london", "westminster",
    ),
    "JPY": (
        "jpy", "yen", "boj", "bank of japan", "ueda", "japan", "japanese",
        "tokyo", "nikkei",
    ),
    "AUD": (
        "aud", "aussie", "australian dollar", "rba", "reserve bank of australia",
        "australia", "australian", "sydney",
    ),
    "CAD": (
        "cad", "loonie", "boc", "bank of canada", "canada", "canadian", "ottawa",
        "macklem",
    ),
}

# ---------------------------------------------------------------------------
# Sentiment lexicon (rule-based macro reading)
# ---------------------------------------------------------------------------
# A hawkish signal is bullish for the currency of the central bank involved:
# higher rates -> wider carry / yield differential -> stronger currency.
HAWKISH: dict[str, float] = {
    "hawkish": 0.95,
    "rate hike": 1.0,
    "hikes rates": 1.0,
    "raises rates": 1.0,
    "raise rates": 1.0,
    "hike rates": 1.0,
    "tightening": 0.85,
    "quantitative tightening": 0.9,
    "higher for longer": 1.0,
    "stay restrictive": 0.7,
    "restrictive": 0.55,
    "sticky inflation": 0.8,
    "inflation remains elevated": 0.85,
    "inflation stays sticky": 0.85,
    "hot inflation": 0.85,
    "inflation accelerates": 0.9,
    "inflation above": 0.7,
    "cpi rises": 0.6,
    "cpi beats": 0.7,
    "above forecasts": 0.6,
    "above expectations": 0.6,
    "beats expectations": 0.7,
    "beats forecasts": 0.7,
    "stronger than expected": 0.7,
    "payrolls beat": 0.85,
    "job gains": 0.5,
    "jobs beat": 0.8,
    "labour market tight": 0.7,
    "resilient": 0.5,
    "robust growth": 0.7,
    "gdp revised up": 0.7,
    "gdp beats": 0.7,
    "fewer cuts": 0.75,
    "signals fewer": 0.6,
    "delays cuts": 0.85,
    "no cuts": 0.6,
    "holds rates": 0.35,
    "hold rates": 0.35,
    "pauses": 0.3,
    "price pressures": 0.4,
    "surplus": 0.45,
    "upgrade": 0.45,
    "record high": 0.4,
    "strengthens": 0.45,
    "rallies": 0.4,
    "surges": 0.4,
    "demand strong": 0.5,
    "carry appeal": 0.6,
    "yield advantage": 0.55,
}

DOVISH: dict[str, float] = {
    "dovish": 0.95,
    "rate cut": 1.0,
    "cuts rates": 1.0,
    "cut rates": 1.0,
    "cuts repo": 1.0,
    "cutting": 0.7,
    "easing": 0.7,
    "easing cycle": 0.8,
    "quantitative easing": 0.9,
    "accommodative": 0.7,
    "stimulus": 0.6,
    "further easing": 0.85,
    "more cuts": 0.85,
    "signals cuts": 0.8,
    "cooling inflation": 0.8,
    "inflation cools": 0.8,
    "cpi eases": 0.75,
    "cpi falls": 0.75,
    "below forecasts": 0.6,
    "below expectations": 0.6,
    "misses expectations": 0.7,
    "weaker than expected": 0.7,
    "disinflation": 0.6,
    "deflation": 0.7,
    "contraction": 0.8,
    "recession": 0.9,
    "gdp contracts": 0.9,
    "gdp falls": 0.8,
    "slump": 0.7,
    "slumping": 0.7,
    "layoffs": 0.6,
    "unemployment rises": 0.8,
    "jobless rate rises": 0.8,
    "wage growth slows": 0.7,
    "weak jobs": 0.8,
    "downside risks": 0.6,
    "growth concerns": 0.7,
    "trade deficit widens": 0.7,
    "deficit widens": 0.6,
    "tariff uncertainty": 0.5,
    "under pressure": 0.5,
    "depreciat": 0.6,
    "weakens": 0.5,
    "slides": 0.45,
    "slips": 0.4,
    "falls": 0.4,
    "tumbles": 0.6,
    "decline": 0.4,
    "deteriorat": 0.6,
}

# ---------------------------------------------------------------------------
# Free RSS sources (no API key required)
# ---------------------------------------------------------------------------
RSS_SOURCES: list[dict] = [
    {"name": "Federal Reserve", "url": "https://www.federalreserve.gov/feeds/press_monetary.xml", "default_ccy": "USD"},
    {"name": "ECB", "url": "https://www.ecb.europa.eu/rss/press.html", "default_ccy": "EUR"},
    {"name": "Bank of England", "url": "https://www.bankofengland.co.uk/rss/news", "default_ccy": "GBP"},
    {"name": "Bank of Japan", "url": "https://www.boj.or.jp/en/rss/whatsnew.xml", "default_ccy": "JPY"},
    {"name": "Reserve Bank of India", "url": "https://www.rbi.org.in/pressreleases_rss.xml", "default_ccy": "INR"},
    {"name": "Reserve Bank of Australia", "url": "https://www.rba.gov.au/rss/rss-cb-media-releases.xml", "default_ccy": "AUD"},
    {"name": "Bank of Canada", "url": "https://www.bankofcanada.ca/content_type/press-releases/feed/", "default_ccy": "CAD"},
    {"name": "FXStreet", "url": "https://www.fxstreet.com/rss/news", "default_ccy": None},
    {"name": "Investing.com", "url": "https://www.investing.com/rss/news_285.rss", "default_ccy": None},
    {"name": "Yahoo Finance", "url": "https://finance.yahoo.com/news/rssindex", "default_ccy": None},
    {"name": "CNBC Economy", "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258", "default_ccy": "USD"},
]

# ---------------------------------------------------------------------------
# Swing-trading scoring parameters
# ---------------------------------------------------------------------------
LOOKBACK_DEFAULT_DAYS = 14
DECAY_HALF_LIFE_DAYS = 7.0          # a 1-week-old headline counts half as much
CONFIDENCE_SCALE = 2.5              # evidence volume -> confidence saturating curve
GLOBAL_SQUASH = 1.6                 # tanh steepness for the -100..+100 score

BADGE_STRONG = 55.0
BADGE_MILD = 22.0

# Pair bias thresholds (base minus quote, rescaled to -100..+100)
PAIR_STRONG = 45.0
PAIR_MILD = 15.0

# Technicals
EMA_FAST_DAILY = 20
EMA_SLOW_DAILY = 200
EMA_FAST_WEEKLY = 10
EMA_SLOW_WEEKLY = 30
RSI_PERIOD = 14
ATR_PERIOD = 14
ATR_STOP_MULT = 1.5
ATR_TARGET_MULT = 3.0               # 2R
