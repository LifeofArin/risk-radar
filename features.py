"""Build macro stress score and disclosure share features."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import config
from data_edgar import load_edgar_data
from data_fred import load_fred_data


def _cache_path(name: str) -> Path:
    return Path(config.DATA_RAW_DIR) / name


def _expanding_winsorize(series: pd.Series) -> pd.Series:
    """Clip each point using expanding quantiles from prior data only."""
    values = []
    for i in range(len(series)):
        history = series.iloc[: i + 1]
        lo = history.quantile(config.WINSORIZE_LOW_PCT)
        hi = history.quantile(config.WINSORIZE_HIGH_PCT)
        val = float(series.iloc[i])
        if hi > lo:
            val = min(max(val, lo), hi)
        values.append(val)
    return pd.Series(values, index=series.index)


def _expanding_zscore(series: pd.Series) -> pd.Series:
    """Z score each point using an expanding mean and std, no future rows."""
    values = []
    for i in range(len(series)):
        history = series.iloc[: i + 1]
        mean = history.mean()
        std = history.std(ddof=0)
        if std == 0 or pd.isna(std):
            values.append(0.0)
        else:
            values.append((float(series.iloc[i]) - mean) / std)
    return pd.Series(values, index=series.index)


def _expanding_scale_0_100(series: pd.Series) -> pd.Series:
    """Map a series to 0 to 100 using expanding min and max only."""
    values = []
    for i in range(len(series)):
        history = series.iloc[: i + 1]
        lo = history.min()
        hi = history.max()
        if hi > lo:
            values.append(100.0 * (float(series.iloc[i]) - lo) / (hi - lo))
        else:
            values.append(0.0)
    return pd.Series(values, index=series.index)


def _fred_wide(fred: pd.DataFrame) -> pd.DataFrame:
    """Pivot cached FRED data to one column per macro series at quarter end."""
    subset = fred.loc[fred["series_id"].isin(config.STRESS_MACRO_SERIES.keys())].copy()
    wide = (
        subset.pivot(index="date", columns="series_id", values="value")
        .sort_index()
        .reset_index()
        .rename(columns={"date": "quarter"})
    )
    wide["quarter"] = pd.to_datetime(wide["quarter"])
    return wide


def _macro_z_frame(fred: pd.DataFrame) -> pd.DataFrame:
    """Expanding z scores for each macro stress input at quarter end."""
    wide = _fred_wide(fred)
    z_frames = []

    for series_id, settings in config.STRESS_MACRO_SERIES.items():
        if series_id not in wide.columns:
            continue
        raw = wide[series_id].astype(float)
        if series_id == config.NBER_RECESSION_SERIES:
            # USREC is cached at its true ex-post dates for the chart backdrop.
            # If it is ever added as a stress input it must carry the NBER
            # announcement lag here, or recession outcomes would leak in.
            raw = raw.shift(config.FRED_USREC_FEATURE_LAG_QUARTERS)
        if settings["invert"]:
            raw = raw * -1.0
        clipped = _expanding_winsorize(raw)
        z = _expanding_zscore(clipped)
        z_frames.append(z.rename(series_id))

    z_matrix = pd.concat(z_frames, axis=1)
    z_matrix["quarter"] = wide["quarter"]
    return z_matrix


def build_macro_stress(fred: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Build the macro stress score from 0 to 100.

    Each input is winsorized and z scored on an expanding window, then averaged.
    """
    if fred is None:
        fred = load_fred_data()

    z_matrix = _macro_z_frame(fred)
    series_cols = [c for c in z_matrix.columns if c != "quarter"]
    avg_z = z_matrix[series_cols].mean(axis=1, skipna=True)
    stress = _expanding_scale_0_100(avg_z)

    out = pd.DataFrame(
        {
            "quarter": z_matrix["quarter"],
            "stress_score": stress,
        }
    )
    return out


def stress_contributions_from_z(
    z_matrix: pd.DataFrame,
    quarter: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Signed z scores for each stress input at one quarter from a cached z matrix."""
    frame = z_matrix.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    if quarter is None:
        row = frame.sort_values("quarter").iloc[-1]
    else:
        quarter = pd.Timestamp(quarter)
        match = frame.loc[frame["quarter"] == quarter]
        if match.empty:
            row = frame.loc[frame["quarter"] <= quarter].sort_values("quarter").iloc[-1]
        else:
            row = match.iloc[-1]

    rows = []
    for series_id in config.STRESS_MACRO_SERIES:
        if series_id not in row.index:
            continue
        rows.append(
            {
                "series_id": series_id,
                "label": config.FRED_SERIES.get(series_id, series_id),
                "z": float(row[series_id]),
            }
        )
    return pd.DataFrame(rows)


def stress_contributions_at(
    fred: pd.DataFrame,
    quarter: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Signed z scores for each stress input at one quarter."""
    return stress_contributions_from_z(_macro_z_frame(fred), quarter)


def _ensure_disclosure_columns(disclosure: pd.DataFrame) -> pd.DataFrame:
    """Backfill columns when reading an older feature cache."""
    out = disclosure.copy()
    out["quarter"] = pd.to_datetime(out["quarter"])
    if "share_pct" not in out.columns and "hits" in out.columns and "denominator" in out.columns:
        out["share_pct"] = np.where(
            out["denominator"] > 0,
            100.0 * out["hits"] / out["denominator"],
            np.nan,
        )
    if "hits_capped" not in out.columns:
        out["hits_capped"] = False
    return out


def build_disclosure_share(edgar: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Disclosure share in percent: the fraction of 10-K and 10-Q filings that
    mention the theme at least once. Numerator is the unique filing count,
    denominator is the total filing count from the SEC form index.
    """
    if edgar is None:
        edgar = load_edgar_data()

    out = edgar.copy()
    out["quarter"] = pd.to_datetime(out["quarter"])
    out["share_pct"] = np.where(
        out["denominator"] > 0,
        100.0 * out["hits"] / out["denominator"],
        np.nan,
    )
    if "hits_capped" not in out.columns:
        out["hits_capped"] = False
    return out.sort_values(["theme", "quarter"]).reset_index(drop=True)


def build_disclosure_composite(disclosure: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Composite disclosure pressure on a 0 to 100 scale, by quarter.

    Each core theme share is rescaled with the same expanding min-max used for
    the macro stress score, then averaged across themes. No future data is used.
    """
    if disclosure is None:
        disclosure = build_disclosure_share()
    core = config.core_theme_names()
    sub = disclosure.loc[disclosure["theme"].isin(core)].copy()
    sub["quarter"] = pd.to_datetime(sub["quarter"])
    wide = sub.pivot_table(index="quarter", columns="theme", values="share_pct").sort_index()

    scaled = pd.DataFrame(index=wide.index)
    for col in wide.columns:
        scaled[col] = _expanding_scale_0_100(wide[col])
    composite = scaled.mean(axis=1, skipna=True)
    return pd.DataFrame(
        {"quarter": composite.index, "disclosure_composite": composite.values}
    )


def compute_divergence(
    macro_stress: pd.Series,
    disclosure_composite: pd.Series,
) -> pd.Series:
    """
    Divergence = disclosure composite minus macro stress, both on 0 to 100.

    Positive means boardroom language is running hotter than the instruments.
    Negative means the instruments are hotter than the boardroom. Both inputs
    must be indexed by quarter so the subtraction aligns.
    """
    return disclosure_composite.sub(macro_stress).rename("divergence")


def build_divergence(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Quarter, macro stress, disclosure composite, and divergence, joined."""
    composite = build_disclosure_composite(disclosure).set_index("quarter")[
        "disclosure_composite"
    ]
    stress = macro.copy()
    stress["quarter"] = pd.to_datetime(stress["quarter"])
    stress_series = stress.set_index("quarter")["stress_score"]
    divergence = compute_divergence(stress_series, composite).dropna()
    out = pd.DataFrame(
        {
            "quarter": divergence.index,
            "macro_stress": stress_series.reindex(divergence.index).values,
            "disclosure_composite": composite.reindex(divergence.index).values,
            "divergence": divergence.values,
        }
    )
    return out.reset_index(drop=True)


def current_stress_percentile(stress_series: pd.Series) -> float:
    """
    Fraction of past quarters with a lower stress score than the latest one.

    Uses only data up to the current quarter, so no future information leaks.
    Returns a value from 0 to 100.
    """
    current = stress_series.iloc[-1]
    history = stress_series.iloc[:-1]
    if history.empty:
        return 0.0
    return float((history < current).mean() * 100)


def compute_trend_indicator(share_series: pd.Series, window: int = 3) -> str:
    """Return up, flat, or down from the three quarter moving average slope."""
    ma = share_series.rolling(window).mean()
    clean = ma.dropna()
    if len(clean) < 2:
        return "flat"
    slope = clean.iloc[-1] - clean.iloc[-2]
    if slope > 0.002:
        return "up"
    if slope < -0.002:
        return "down"
    return "flat"


def rank_anxiety_movers(
    disclosure: pd.DataFrame,
    as_of_quarter: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """
    Rank core and watchlist themes by share change over the lookback window.

    Change is latest share minus share four quarters earlier, in percentage points.
    Rows with a capped EDGAR numerator on the latest quarter are skipped.
    """
    lookback = config.ANXIETY_RANK_LOOKBACK_QUARTERS
    if as_of_quarter is not None:
        as_of_quarter = pd.Timestamp(as_of_quarter)
        disclosure = disclosure.loc[pd.to_datetime(disclosure["quarter"]) <= as_of_quarter]

    rows = []
    active = config.active_disclosure_themes()

    for theme, group in disclosure.groupby("theme"):
        if theme not in active:
            continue
        part = group.sort_values("quarter")
        if len(part) <= lookback:
            continue
        latest = part.iloc[-1]
        if latest.get("hits_capped", False):
            continue
        prior = part.iloc[-1 - lookback]
        change = latest["share_pct"] - prior["share_pct"]
        spark = part.tail(config.SPARKLINE_QUARTERS)["share_pct"].tolist()
        rows.append(
            {
                "theme": theme,
                "quarter": latest["quarter"],
                "share_pct": float(latest["share_pct"]),
                "prior_share_pct": float(prior["share_pct"]),
                "share_change_pp": float(change),
                "sparkline": spark,
                "hits_method": latest.get("hits_method"),
            }
        )

    ranked = pd.DataFrame(rows)
    if ranked.empty:
        return ranked
    ranked = ranked.sort_values("share_change_pp", ascending=False).reset_index(drop=True)
    return _dedupe_movers_by_display_name(ranked)


def _dedupe_movers_by_display_name(ranked: pd.DataFrame) -> pd.DataFrame:
    """Keep one row per UI label, preferring the largest share change."""
    seen: set[str] = set()
    keep: list[int] = []
    for idx, row in ranked.iterrows():
        label = config.theme_display_name(str(row["theme"]))
        if label in seen:
            continue
        seen.add(label)
        keep.append(idx)
    return ranked.loc[keep].reset_index(drop=True)


def build_features(force_refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Build and cache macro stress and disclosure share tables."""
    macro_cache = _cache_path(config.FEATURES_MACRO_CACHE)
    disclosure_cache = _cache_path(config.FEATURES_DISCLOSURE_CACHE)

    if not force_refresh and macro_cache.exists() and disclosure_cache.exists():
        macro = pd.read_parquet(macro_cache)
        disclosure = pd.read_parquet(disclosure_cache)
        disclosure = _ensure_disclosure_columns(disclosure)
        if "hits_capped" in disclosure.columns:
            return {"macro": macro, "disclosure": disclosure}

    fred = load_fred_data()
    edgar = load_edgar_data()

    macro = build_macro_stress(fred)
    disclosure = build_disclosure_share(edgar)

    macro_cache.parent.mkdir(parents=True, exist_ok=True)
    macro.to_parquet(macro_cache, index=False)
    disclosure.to_parquet(disclosure_cache, index=False)

    return {"macro": macro, "disclosure": disclosure}


if __name__ == "__main__":
    features = build_features()
    macro = features["macro"]
    disclosure = features["disclosure"]

    print(f"Macro stress rows: {len(macro)}")
    print(f"Latest stress: {macro.iloc[-1]['stress_score']:.1f}")
    print(f"Disclosure rows: {len(disclosure)}")
    print("\nTop anxiety movers:")
    print(rank_anxiety_movers(disclosure).head(5).to_string(index=False))
