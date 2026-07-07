"""Shared settings for Risk Radar."""

from __future__ import annotations

from datetime import date

# FRED macro series pulled from public CSV downloads.
FRED_SERIES = {
    "T10Y3M": "10 year minus 3 month Treasury spread",
    "BAA10Y": "Moody's Baa less 10 year Treasury spread",
    "ICSA": "Initial jobless claims",
    "CPIAUCSL": "Consumer price index",
    "USREC": "NBER recession flag",
}

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
FRED_START = "2000-01-01"
FRED_END = date.today().isoformat()
FRED_FETCH_MAX_ATTEMPTS = 3
FRED_FETCH_RETRY_WAIT_SECONDS = 2

# Release lag in quarters for slow series, applied after resampling to quarter end.
# CPI and claims publish a few weeks after the period. One quarter is conservative.
# USREC is deliberately not here. It only drives the ex-post recession band backdrop,
# so it stays at its true dates. See FRED_USREC_FEATURE_LAG_QUARTERS.
FRED_RELEASE_LAG_QUARTERS = {
    "CPIAUCSL": 1,
    "ICSA": 1,
}
FRED_LAGGED_SERIES = tuple(FRED_RELEASE_LAG_QUARTERS)

# NBER announces recession dates 6 to 18 months after the fact and backdates them.
# USREC is used only as an ex-post, revised backdrop, never as a live scoring input.
# If it is ever added to the stress score, it must carry at least this lag so no
# future information leaks in. Do not use a shorter lag.
FRED_USREC_FEATURE_LAG_QUARTERS = 6

# Macro inputs for the stress score. invert=True flips sign before scoring.
STRESS_MACRO_SERIES = {
    "T10Y3M": {"invert": True},
    "BAA10Y": {"invert": False},
    "ICSA": {"invert": False},
    "CPIAUCSL": {"invert": False},
}

WINSORIZE_LOW_PCT = 0.02
WINSORIZE_HIGH_PCT = 0.98

FEATURES_MACRO_CACHE = "features_macro.parquet"
FEATURES_DISCLOSURE_CACHE = "features_disclosure.parquet"

# EDGAR full text search settings.
EDGAR_BASE_URL = "https://efts.sec.gov/LATEST/search-index"
EDGAR_USER_AGENT = "Arin Gupta agupta17@umd.edu"
EDGAR_FORMS = "10-K,10-Q"
EDGAR_RATE_LIMIT_SECONDS = 0.15
# EDGAR full text search supports 2001 onward (2000 and earlier return zero).
# The cached pull covers 2005 to now. Set to 2001 and re-pull (e.g. on Zerve, where
# network works) to extend coverage. The loader handles the extra quarters safely.
EDGAR_START_YEAR = 2005
EDGAR_DATE_RANGE = "custom"
EDGAR_HIT_CAP = 10000
EDGAR_FORM_INDEX_URL = "https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{qtr}/form.idx"
EDGAR_FORM_TYPES_EXACT = ("10-K", "10-Q")
SHARE_WARN_THRESHOLD_PCT = 60.0
EDGAR_FETCH_MAX_ATTEMPTS = 6
EDGAR_FETCH_RETRY_WAIT_SECONDS = 2
EDGAR_FETCH_RETRY_WAIT_SECONDS_500 = 10
EDGAR_DISCLOSURE_CACHE = "edgar_disclosure.parquet"
EDGAR_DENOMINATOR_CACHE = "edgar_denominator.parquet"
EDGAR_HITS_CACHE = "edgar_hits.parquet"

# Core themes drive the fixed analysis and crossover pairings.
CORE_THEMES = [
    {
        "name": "Recession",
        "query": '"recession" OR "economic downturn"',
        "macro": "T10Y3M",
    },
    {
        "name": "Inflation",
        "query": '"inflation" OR "inflationary"',
        "macro": "CPIAUCSL",
    },
    {
        "name": "Tariff",
        "query": '"tariff" OR "tariffs"',
        "macro": None,
    },
    {
        "name": "Supply chain",
        "query": '"supply chain" OR "supply chains"',
        "macro": None,
    },
    {
        "name": "Artificial intelligence",
        "query": '"artificial intelligence"',
        "macro": None,
    },
    {
        "name": "Cybersecurity",
        "query": '"cybersecurity" OR "cyber incident" OR "data breach"',
        "macro": None,
    },
]

# Watchlist phrases are ranked by recent share change, not pinned in crossover.
WATCHLIST = {
    "Trade and geopolitics": [
        '"trade war"',
        '"sanctions"',
        '"export controls"',
    ],
    "Technology": [
        '"generative AI"',
        '"machine learning"',
    ],
    "Rates and credit": [
        '"interest rate" OR "interest rates"',
        '"liquidity"',
        '"credit default" OR "default risk"',
    ],
    "Labor": [
        '"labor shortage" OR "labor shortages"',
    ],
    "Climate and energy": [
        '"climate change"',
        '"energy prices" OR "energy costs"',
    ],
    "Health": [
        '"pandemic"',
    ],
}

# Boilerplate watchlist phrases kept for charts but excluded from anxiety ranking.
STRUCTURAL_WATCHLIST_PHRASES = {
    '"interest rate" OR "interest rates"',
    '"liquidity"',
    '"credit default" OR "default risk"',
}

DOCUMENT_COUNT_SHARE_NOTE = (
    "Document count, not filing count, may be slightly overstated."
)

# Rank every core and watchlist phrase by share change over this many quarters.
ANXIETY_RANK_LOOKBACK_QUARTERS = 4
TOP_ANXIETY_COUNT = 3

# Default crossover uses the first core theme that has a macro pairing.
CROSSOVER_THEME_NAME = "Recession"

# Cross correlation lag window in quarters.
LEADLAG_MIN_LAG = -8
LEADLAG_MAX_LAG = 8
# Minimum overlapping points after differencing before a lag correlation is trusted.
LEADLAG_MIN_VALID_POINTS = 15
# A peak counts as distinguishable when its absolute correlation clears the median
# absolute correlation across all lags by at least this margin.
LEADLAG_DISTINGUISHABLE_MARGIN = 0.10

# Design tokens for the Streamlit app.
COLORS = {
    "ink": "#0B1220",
    "panel": "#151F30",
    "panel_raised": "#1C283C",
    "border": "#2D3F5C",
    "border_subtle": "#212E44",
    "paper": "#E8EDF4",
    "muted": "#8B9BB5",
    "interactive": "#D4A853",
    "macro": "#6BA4FF",
    "disclosure": "#E8B86D",
    "calm": "#5BC4A8",
    "warn": "#E8B86D",
    "alarm": "#F07178",
    "accent": "#8B9BB5",
    "chart_muted": "#3A4D66",
}

FONTS = {
    "heading": "Space Grotesk",
    "body": "IBM Plex Sans",
    "mono": "IBM Plex Mono",
}

# One fixed hue per core theme so lines stay recognizable on the disclosure chart.
DISCLOSURE_THEME_COLORS = {
    "Recession": "#F07178",
    "Inflation": "#E8B86D",
    "Tariff": "#6BA4FF",
    "Supply chain": "#A78BFA",
    "Artificial intelligence": "#5BC4A8",
    "Cybersecurity": "#FF9F6B",
}

CHART_LINE_COLORS = list(DISCLOSURE_THEME_COLORS.values())

# Extra hues for watchlist overlays only. Kept separate from core theme colors.
WATCHLIST_CHART_COLORS = [
    "#E879A8",
    "#94D2BD",
    "#C9B87A",
    "#7EB8DA",
    "#D4A5FF",
    "#F4A261",
    "#90BE6D",
    "#577590",
    "#43AA8B",
    "#B5838D",
    "#6D6875",
    "#FFD166",
    "#9B5DE5",
]

CHART_GRID = "#243044"
CHART_MACRO_LINE = COLORS["macro"]
CHART_DISCLOSURE_LINE = COLORS["disclosure"]
CHART_STRESS_LINE = "#F0A060"
CHART_STRESS_FILL = "rgba(240, 160, 96, 0.12)"
CHART_HEIGHT_MAIN = 380
CHART_HEIGHT_CROSSOVER = 360
RESPONSIVE_STACK_BREAKPOINT_PX = 1280

# NBER recession shading and shock markers on time series charts.
NBER_RECESSION_SERIES = "USREC"
RECESSION_BAND_COLOR = "rgba(240, 113, 120, 0.09)"
# USREC is backdated by NBER, so the bands are an ex-post reference, not a live input.
RECESSION_BAND_LABEL = "NBER recession dates (ex-post, revised)"
SHOCK_MARKERS = [
    {"label": "2008", "quarter": "2008-09-30"},
    {"label": "2020", "quarter": "2020-03-31"},
    {"label": "2022", "quarter": "2022-03-31"},
]
SHOCK_LINE_COLOR = "rgba(139, 155, 181, 0.42)"
SPARKLINE_QUARTERS = 8

# Standout readouts and interaction copy.
INTERACTION_ACCENT = COLORS["interactive"]
STRESS_LANGUAGE_GAP_THEME = "Recession"
STRESS_LANGUAGE_GAP_WIDE = 20.0

# Research validation: out-of-sample event study, not a trading strategy.
VALIDATION_FORWARD_QUARTERS = 4
VALIDATION_MIN_BUCKET_N = 5
VALIDATION_SIGNIFICANCE_T = 1.96
VALIDATION_OUTCOMES = [
    {
        "series_id": "BAA10Y",
        "label": "Baa credit spread",
        "forward_label": "4-quarter spread change",
        "unit": "pp",
        "wide_positive_expects": "widen",
    },
    {
        "series_id": "T10Y3M",
        "label": "Yield curve (10Y minus 3M)",
        "forward_label": "4-quarter spread change",
        "unit": "pp",
        "wide_positive_expects": "flatten",
    },
]
VALIDATION_BUCKET_LABELS = {
    "wide_positive": "Macro ahead of recession talk",
    "wide_negative": "Recession talk ahead of macro",
    "aligned": "Roughly aligned",
}
VALIDATION_DISCLAIMER = (
    "Illustrative research only. Not investment advice. No transaction costs, "
    "no position sizing, and no claim of tradable alpha."
)
WARM_SCRUB_QUARTER_LIMIT = 20
ROTATION_FLAT_PP = 0.5
ROTATION_ANCHOR_THEMES = ("Recession", "Inflation")
CORRELATION_WEAK_THRESHOLD = 0.25
CROSSOVER_MIN_PAIRED_QUARTERS = 20
CROSSOVER_DRAG_HINT = (
    "Drag the lag slider until the two lines line up. That is your best guess at timing."
)
INFLATION_SMALL_SAMPLE_NOTE = (
    "Inflation has few clean historical episodes, read that pair as directional."
)
BROAD_DISCLOSURE_THEMES = ("Inflation", "Cybersecurity")
SHARE_HIGH_THRESHOLD_PCT = 50.0
EPISODE_SNAPSHOTS = [
    {
        "label": "2008 Q3",
        "quarter": "2008-09-30",
        "note": "Global Financial Crisis",
        "slug": "gfc",
        "human_title": "Banks under stress",
        "human_blurb": "Lehman had just failed. Credit froze and fear spread through markets.",
    },
    {
        "label": "2020 Q1",
        "quarter": "2020-03-31",
        "note": "COVID shock",
        "slug": "covid",
        "human_title": "Lockdowns begin",
        "human_blurb": "Cities went quiet overnight. Jobless claims spiked and firms had no playbook.",
    },
    {
        "label": "2022 Q1",
        "quarter": "2022-03-31",
        "note": "Rate shock",
        "slug": "rates",
        "human_title": "Inflation bites",
        "human_blurb": "Prices at the pump and grocery store climbed fast. The Fed started hiking rates.",
    },
]
EPISODE_TABLE_HEADERS = [
    {
        "label": "Episode",
        "tooltip": "Fixed shock date. Use the jump buttons above to scrub the dashboard to that quarter.",
    },
    {
        "label": "Stress",
        "tooltip": "Macro stress score from 0 to 100 at that quarter. Higher means worse readings on yield curve, spreads, claims, and inflation.",
    },
    {
        "label": "Top theme",
        "tooltip": "Core filing theme with the highest share that quarter, and the percent of 10-K and 10-Q reports that mentioned it.",
    },
    {
        "label": "Recession share",
        "tooltip": "Percent of filings that quarter mentioning recession or economic downturn language.",
    },
    {
        "label": "Best lag",
        "tooltip": "Who moved first on history through that date. Positive means macro led recession talk. Negative means filings led. Measured in quarters.",
    },
]

# Dashboard copy and panel subtitles.
PROJECT_DESCRIPTION_LEAD = (
    "When the economy starts to turn, two groups notice early: the bond market, "
    "which reprices risk in real time, and corporate management, which starts "
    "writing about it in SEC filings. These two signals do not always move "
    "together. Sometimes the market sounds the alarm first. Sometimes management "
    "starts hedging their language in filings months before the instruments catch "
    "up. Risk Radar puts both signals on one screen, measures which one speaks "
    "first, and asks in real time: are the instruments and the boardroom telling "
    "the same story?"
)
PROJECT_DESCRIPTION_HOW = (
    "The macro lens pulls five FRED series (yield curve, high-yield spread, "
    "jobless claims, CPI, NBER recession flag) and compresses them into a 0-to-100 "
    "stress composite using expanding-window z-scores with publication lags applied "
    "to each series. The disclosure lens queries SEC EDGAR full-text search for six "
    "risk themes across all 10-K and 10-Q filings since 2005, normalized as a share "
    "of filing volume each quarter to remove the filing growth trend. A walk-forward "
    "logistic regression tests whether adding disclosure shares to the macro features "
    "changes next-quarter stress prediction. The macro-only model reached AUC 0.70. "
    "Adding disclosure shares produced AUC 0.63, and the macro data alone carries the "
    "predictive signal, so the filing language does not add to it at this sample "
    "size. The one distinguishable lead/lag result is CPI changes leading inflation "
    "filing language by approximately one quarter (correlation 0.19). The recession "
    "versus yield curve relationship did not survive detrending."
)
PROJECT_DESCRIPTION_METHODOLOGY = (
    "Three design choices matter. First, no future information enters any feature: "
    "every z-score and percentile is computed on an expanding window from the start "
    "of the sample to the current quarter only. CPI and jobless claims are lagged "
    "one full quarter. USREC is lagged six quarters to approximate the NBER "
    "announcement delay. Second, cross-correlations are computed on "
    "first-differenced series to avoid spurious correlation between trending levels. "
    "Third, the EDGAR cap at 10,000 results per query is detected via the relation "
    "field and resolved by splitting high-volume queries into monthly sub-windows, "
    "so every count in the dataset is exact."
)

APP_INTRO = (
    "Risk Radar compares public economic gauges to the words companies use in SEC "
    "filings. Drag the quarter slider to replay history, or jump to past shocks."
)
HERO_QUESTION = (
    "When risk builds, do companies see it coming, or only admit it afterward?"
)
PANEL_SUBTITLES = {
    "macro": "How stressed is the system right now, by the numbers.",
    "disclosure": "What are companies actually worried about, in their own words.",
    "crossover": "Do the worries show up before or after the data moves.",
    "watchlist": "Share change and sparklines follow the as-of quarter slider.",
}
LAYMAN_HOW_TO_READ_LINES = [
    "Macro stress (0 to 100) blends four public gauges: the yield curve, corporate bond spreads, jobless claims, and inflation.",
    "Filing share is the percent of 10-K and 10-Q reports that mention a theme that quarter. We search SEC text, not headlines.",
    "The gap line compares the stress score to recession talk in filings. A big positive gap means the numbers look worse than what companies are saying.",
    "Crossover asks who moved first on history: the macro line or filing language. Drag the lag slider to line the two series up.",
]
HOW_TO_READ_LINES = [
    "Macro stress uses expanding-window winsorized z scores. Slow FRED series carry a one quarter release lag.",
    "Disclosure share is phrase hits divided by the count of 10-K and 10-Q filings in that quarter.",
    "Cross correlation and the stress score never use future quarters. Each point only sees the past.",
]
LAYMAN_MACRO_LABELS = {
    "T10Y3M": "yield curve spread",
    "BAA10Y": "corporate bond spread",
    "ICSA": "jobless claims",
    "CPIAUCSL": "consumer prices",
}
MACRO_TREND_LOOKBACK_QUARTERS = 4
MACRO_TREND_FLAT_PCT = 2.0


def disclosure_theme_color(theme_name: str, index: int = 0) -> str:
    """Stable line color for a core disclosure theme."""
    return DISCLOSURE_THEME_COLORS.get(
        theme_name,
        CHART_LINE_COLORS[index % len(CHART_LINE_COLORS)],
    )


def watchlist_chart_color(query: str) -> str:
    """Stable chart line color for a watchlist phrase, distinct from core themes."""
    order = sorted(watchlist_queries(), key=lambda q: theme_display_name(q).lower())
    idx = order.index(query)
    return WATCHLIST_CHART_COLORS[idx % len(WATCHLIST_CHART_COLORS)]


def episode_by_label(label: str) -> dict | None:
    """Lookup fixed shock episode metadata by display label."""
    for episode in EPISODE_SNAPSHOTS:
        if episode["label"] == label:
            return episode
    return None


# Friendly labels for watchlist search strings shown in the UI.
THEME_DISPLAY_NAMES: dict[str, str] = {
    '"interest rate" OR "interest rates"': "Interest rates",
    '"climate change"': "Climate change",
    '"trade war"': "Trade war",
    '"sanctions"': "Sanctions",
    '"export controls"': "Export controls",
    '"generative AI"': "Generative AI",
    '"machine learning"': "Machine learning",
    '"liquidity"': "Liquidity",
    '"credit default" OR "default risk"': "Credit default risk",
    '"labor shortage" OR "labor shortages"': "Labor shortages",
    '"energy prices" OR "energy costs"': "Energy costs",
    '"pandemic"': "Pandemic",
}


def theme_display_name(raw: str) -> str:
    """Plain label for a theme or watchlist phrase."""
    if raw in THEME_DISPLAY_NAMES:
        return THEME_DISPLAY_NAMES[raw]
    core = core_theme_names()
    if raw in core:
        return raw
    cleaned = raw.replace('"', "").split(" OR ")[0].strip()
    if not cleaned:
        return raw
    return cleaned[0].upper() + cleaned[1:] if cleaned[0].islower() else cleaned


def core_theme_names() -> set[str]:
    """Display names for themes pinned on the disclosure chart."""
    return {item["name"] for item in CORE_THEMES}


def active_disclosure_themes() -> set[str]:
    """Core plus current watchlist phrases. Excludes retired and structural cache keys."""
    return core_theme_names() | watchlist_queries()


def is_active_disclosure_theme(theme: str) -> bool:
    return theme in active_disclosure_themes()


def watchlist_queries() -> set[str]:
    """Raw EDGAR query keys for watchlist phrases, minus structural boilerplate."""
    queries: set[str] = set()
    for phrases in WATCHLIST.values():
        queries.update(phrases)
    return queries - STRUCTURAL_WATCHLIST_PHRASES


def is_structural_phrase(query_or_theme: str) -> bool:
    return query_or_theme in STRUCTURAL_WATCHLIST_PHRASES


def share_uses_document_count(hits_method: str | None) -> bool:
    if hits_method is None:
        return True
    return str(hits_method) != "filing_dedup"


def is_core_theme(theme: str) -> bool:
    return theme in core_theme_names()


def is_watchlist_theme(theme: str) -> bool:
    return theme in watchlist_queries()


def can_show_on_chart(theme: str) -> bool:
    """Themes the filing share chart can highlight or overlay."""
    return is_core_theme(theme) or is_watchlist_theme(theme)


def chart_theme_slug_map() -> dict[str, str]:
    """Stable slug to raw theme key for chart cache and Streamlit keys."""
    mapping: dict[str, str] = {}
    for item in CORE_THEMES:
        slug = "core-" + item["name"].lower().replace(" ", "-")
        mapping[slug] = item["name"]
    for queries in WATCHLIST.values():
        for query in queries:
            slug = "wl-" + theme_display_name(query).lower().replace(" ", "-")
            mapping[slug] = query
    return mapping


def resolve_theme_key(theme: str | None) -> str | None:
    """Map UI labels back to the raw disclosure theme key when needed."""
    if not theme:
        return None
    raw = str(theme).strip()
    if is_core_theme(raw) or is_watchlist_theme(raw):
        return raw
    for key, label in THEME_DISPLAY_NAMES.items():
        if label == raw:
            return key
    for key in watchlist_queries():
        if theme_display_name(key) == raw:
            return key
    for item in CORE_THEMES:
        if item["name"] == raw:
            return item["name"]
    return raw


def theme_focus_slug(theme: str | None) -> str:
    """ASCII slug for caching and chart widget keys."""
    resolved = resolve_theme_key(theme)
    if not resolved:
        return "none"
    for slug, raw in chart_theme_slug_map().items():
        if raw == resolved:
            return slug
    return "unknown"


def theme_from_focus_slug(slug: str) -> str | None:
    if slug == "none":
        return None
    return chart_theme_slug_map().get(slug)


def chart_focus_options() -> list[tuple[str, str | None]]:
    """Labels and theme keys for the chart focus picker."""
    items: list[tuple[str, str | None]] = [("Core themes only", None)]
    for item in CORE_THEMES:
        items.append((f"Highlight: {item['name']}", item["name"]))
    for query in sorted(watchlist_queries(), key=lambda q: theme_display_name(q).lower()):
        items.append((f"Overlay: {theme_display_name(query)}", query))
    return items


def chart_focus_label_for_theme(theme: str | None) -> str:
    """Selectbox label for a chart focus theme key."""
    resolved = resolve_theme_key(theme)
    for label, key in chart_focus_options():
        if key == resolved:
            return label
    return "Core themes only"



DATA_RAW_DIR = "data/raw"
DATA_PROCESSED_DIR = "data/processed"

# Wide feature table column names for the DuckDB store and the model.
CORE_THEME_SHARE_COLUMNS = {
    "Recession": "recession_share",
    "Inflation": "inflation_share",
    "Tariff": "tariff_share",
    "Supply chain": "supply_chain_share",
    "Artificial intelligence": "ai_share",
    "Cybersecurity": "cyber_share",
}


def macro_z_column(series_id: str) -> str:
    """Column name for a macro input z score in the feature table."""
    return series_id.lower() + "_z"


# Stress regime label bands on the 0 to 100 score. Used by the scoring API.
STRESS_CALM_MAX = 40.0
STRESS_WARN_MAX = 70.0
# Walk forward settings for the next quarter stress direction model.
MODEL_N_SPLITS = 5
MODEL_AUC_NOISE_BAND = 0.05


def stress_regime_label(score: float) -> str:
    """Map a 0 to 100 stress score to a plain regime label."""
    if score < STRESS_CALM_MAX:
        return "calm"
    if score < STRESS_WARN_MAX:
        return "warn"
    return "alarm"


# Named events for chart annotations. Quarter strings parse to quarter end dates.
CRISIS_EVENTS = [
    {"quarter": "2007Q3", "label": "Credit crunch begins"},
    {"quarter": "2008Q3", "label": "Lehman collapse"},
    {"quarter": "2009Q2", "label": "Trough of GFC"},
    {"quarter": "2020Q1", "label": "COVID shock"},
    {"quarter": "2020Q2", "label": "Fed emergency response"},
    {"quarter": "2022Q1", "label": "Rate hike cycle starts"},
    {"quarter": "2023Q1", "label": "SVB failure"},
]

# Three well-spaced events for small charts where the full set would overlap.
# Matches the macro chart shock markers, so the whole dashboard stays consistent.
CRISIS_EVENTS_MAJOR = [
    {"quarter": "2008Q3", "label": "Lehman collapse"},
    {"quarter": "2020Q1", "label": "COVID shock"},
    {"quarter": "2022Q1", "label": "Rate hikes begin"},
]

# Plain English labels for the model feature columns. Keys match the feature
# table columns built in store.py (macro z scores and disclosure shares).
FEATURE_LABELS = {
    "t10y3m_z": "Yield curve slope",
    "baa10y_z": "Credit spread",
    "icsa_z": "Jobless claims change",
    "cpiaucsl_z": "Inflation pace",
    "recession_share": "Recession mentions (filings)",
    "inflation_share": "Inflation mentions (filings)",
    "tariff_share": "Tariff mentions (filings)",
    "supply_chain_share": "Supply chain mentions (filings)",
    "ai_share": "AI mentions (filings)",
    "cyber_share": "Cyber risk mentions (filings)",
}

# Theme and macro pairs for the lead and lag explorer. Values map to the
# analyze_pair interface: (core theme name, FRED series id, display name).
# Inflation vs CPI is first because it is the only distinguishable result.
LEADLAG_PAIRS = {
    "Inflation vs CPI": ("Inflation", "CPIAUCSL", "CPI"),
    "Recession vs yield curve": ("Recession", "T10Y3M", "yield curve"),
    "Supply chain vs credit spread": ("Supply chain", "BAA10Y", "credit spread"),
    "Tariff vs yield curve": ("Tariff", "T10Y3M", "yield curve"),
    "AI vs credit spread": ("Artificial intelligence", "BAA10Y", "credit spread"),
    "Cyber vs credit spread": ("Cybersecurity", "BAA10Y", "credit spread"),
}


# Trend arrow and color for a disclosure theme. Flat uses a box dash, not an
# em dash, so the writing audit stays clean.
TREND_DISPLAY = {
    "up": {"symbol": "▲", "color": COLORS["alarm"]},
    "flat": {"symbol": "─", "color": COLORS["muted"]},
    "down": {"symbol": "▼", "color": COLORS["calm"]},
}


def quarter_label_to_timestamp(label: str):
    """Convert a label like 2008Q3 to its quarter end timestamp."""
    import pandas as pd

    return pd.Period(label, freq="Q").end_time.normalize()


def crossover_theme_names() -> list[str]:
    """Core themes that have a macro pairing for the crossover panel."""
    return [theme["name"] for theme in CORE_THEMES if theme["macro"]]
