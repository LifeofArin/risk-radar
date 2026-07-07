"""Measure lead and lag between disclosure share and macro series."""

from __future__ import annotations

import numpy as np
import pandas as pd

import config
from data_fred import load_fred_data
from features import build_disclosure_share


def _core_theme_by_name(name: str) -> dict:
    for theme in config.CORE_THEMES:
        if theme["name"] == name:
            return theme
    raise ValueError(f"Unknown core theme: {name}")


def _macro_invert(series_id: str) -> bool:
    settings = config.STRESS_MACRO_SERIES.get(series_id)
    if settings is None:
        return False
    return bool(settings["invert"])


def _macro_series(fred: pd.DataFrame, series_id: str) -> pd.DataFrame:
    subset = fred.loc[fred["series_id"] == series_id, ["date", "value"]].copy()
    subset = subset.rename(columns={"date": "quarter", "value": "macro_value"})
    subset["quarter"] = pd.to_datetime(subset["quarter"])
    if _macro_invert(series_id):
        subset["macro_value"] = subset["macro_value"] * -1.0
    return subset.sort_values("quarter")


def _disclosure_series(disclosure: pd.DataFrame, theme_name: str) -> pd.DataFrame:
    subset = disclosure.loc[disclosure["theme"] == theme_name, ["quarter", "share_pct"]].copy()
    subset["quarter"] = pd.to_datetime(subset["quarter"])
    return subset.sort_values("quarter")


def _aligned_pair(
    disclosure: pd.DataFrame,
    macro: pd.DataFrame,
) -> pd.DataFrame:
    merged = disclosure.merge(macro, on="quarter", how="inner")
    merged = merged.dropna(subset=["share_pct", "macro_value"])
    return merged.sort_values("quarter").reset_index(drop=True)


def cross_correlation_by_lag(
    disclosure: pd.Series,
    macro: pd.Series,
    min_lag: int | None = None,
    max_lag: int | None = None,
) -> pd.DataFrame:
    """
    Correlate the first differences of disclosure[t] and macro[t - lag].

    Both series trend over time, so correlating their levels would be spurious.
    Differencing strips the shared trend and leaves quarter to quarter moves.
    Positive lag means macro leads disclosure.
    Negative lag means disclosure leads macro.
    """
    if min_lag is None:
        min_lag = config.LEADLAG_MIN_LAG
    if max_lag is None:
        max_lag = config.LEADLAG_MAX_LAG

    d_disclosure = disclosure.diff()
    d_macro = macro.diff()

    rows = []
    for lag in range(min_lag, max_lag + 1):
        shifted_macro = d_macro.shift(lag)
        valid = d_disclosure.notna() & shifted_macro.notna()
        if valid.sum() < config.LEADLAG_MIN_VALID_POINTS:
            corr = np.nan
        else:
            corr = d_disclosure.loc[valid].corr(shifted_macro.loc[valid])
        rows.append({"lag": lag, "correlation": corr})

    return pd.DataFrame(rows)


def leadlag_distinguishable(corr_table: pd.DataFrame, best_correlation: float | None) -> bool:
    """
    True when the peak stands clear of the noise floor.

    Compares the peak absolute correlation to the median absolute correlation
    across all tested lags. A peak that barely clears the median is not a signal.
    """
    if best_correlation is None or pd.isna(best_correlation):
        return False
    corrs = corr_table["correlation"].dropna()
    if corrs.empty:
        return False
    median_abs = corrs.abs().median()
    return abs(best_correlation) > median_abs + config.LEADLAG_DISTINGUISHABLE_MARGIN


def leadlag_note(
    theme_name: str,
    macro_id: str,
    peak: dict,
    corr_table: pd.DataFrame,
    distinguishable: bool,
) -> str:
    """One paragraph for the crossover panel, with the honesty caveat."""
    base = describe_lead_lag(theme_name, macro_id, peak["lag"], corr_table=corr_table)
    if peak["lag"] is None or pd.isna(peak["correlation"]):
        return base
    if distinguishable:
        strength = "This peak is distinguishable from noise."
    else:
        strength = (
            "This peak is not clearly distinguishable from noise, so read it as a "
            "weak signal."
        )
    return f"{base} Peak correlation {peak['correlation']:.2f}. {strength}"


def best_lag(corr_table: pd.DataFrame) -> dict:
    """Return the lag row with the highest absolute correlation."""
    ranked = corr_table.dropna(subset=["correlation"]).copy()
    if ranked.empty:
        return {"lag": None, "correlation": np.nan}

    idx = ranked["correlation"].abs().idxmax()
    row = ranked.loc[idx]
    return {"lag": int(row["lag"]), "correlation": float(row["correlation"])}


def quarters_phrase(count: int) -> str:
    """Grammar helper for lag readouts."""
    n = abs(int(count))
    word = "quarter" if n == 1 else "quarters"
    return f"{n} {word}"


def lag_timing_phrase(lag: int, corr_table: pd.DataFrame) -> str:
    """Display timing from the correlation curve shape, not peak selection."""
    n = abs(int(lag))
    if n == 0:
        return "0 quarters"

    peak_row = corr_table.loc[corr_table["lag"] == lag]
    if peak_row.empty:
        return quarters_phrase(n)

    peak_corr = float(peak_row.iloc[0]["correlation"])
    peak_abs = abs(peak_corr)

    if lag > 0:
        neighbor_rows = corr_table.loc[corr_table["lag"].isin([lag - 1, lag + 1]) & (corr_table["lag"] > 0)]
        near = corr_table.loc[(corr_table["lag"] > 0) & (corr_table["correlation"].abs() >= peak_abs - 0.05)]
    elif lag < 0:
        neighbor_rows = corr_table.loc[corr_table["lag"].isin([lag - 1, lag + 1]) & (corr_table["lag"] < 0)]
        near = corr_table.loc[(corr_table["lag"] < 0) & (corr_table["correlation"].abs() >= peak_abs - 0.05)]
    else:
        neighbor_rows = corr_table.iloc[0:0]
        near = corr_table.iloc[0:0]

    if not neighbor_rows.empty:
        neighbor_peak = float(neighbor_rows["correlation"].abs().max())
        if peak_abs - neighbor_peak > 0.05:
            return quarters_phrase(n)

    near_lags = sorted(int(x) for x in near["lag"].tolist())
    if len(near_lags) >= 2:
        lo, hi = abs(near_lags[0]), abs(near_lags[-1])
        if lo != hi:
            return f"roughly {lo} to {hi} quarters"

    return quarters_phrase(n)


def describe_lead_lag(
    theme_name: str,
    macro_id: str,
    lag: int | None,
    corr_table: pd.DataFrame | None = None,
) -> str:
    """Plain words for which series leads."""
    macro_label = config.FRED_SERIES.get(macro_id, macro_id)

    if lag is None:
        return f"Not enough overlap to compare {theme_name} and {macro_label}."

    if lag > 0:
        timing = lag_timing_phrase(lag, corr_table) if corr_table is not None else quarters_phrase(lag)
        lead_by = timing if timing.startswith("roughly") else f"about {timing}"
        return (
            f"{macro_label} tends to move before {theme_name} filing language "
            f"by {lead_by}."
        )
    if lag < 0:
        timing = (
            lag_timing_phrase(lag, corr_table) if corr_table is not None else quarters_phrase(abs(lag))
        )
        lead_by = timing if timing.startswith("roughly") else f"about {timing}"
        return (
            f"{theme_name} filing language tends to move before {macro_label} "
            f"by {lead_by}."
        )
    return (
        f"{theme_name} filing language and {macro_label} tend to move in the "
        f"same quarter."
    )


def analyze_pair(
    theme_name: str | None = None,
    macro_id: str | None = None,
    disclosure: pd.DataFrame | None = None,
    fred: pd.DataFrame | None = None,
) -> dict:
    """
    Cross correlate one disclosure theme against one macro series.

    Defaults to the crossover pair from config.
    """
    if theme_name is None:
        theme_name = config.CROSSOVER_THEME_NAME

    theme = _core_theme_by_name(theme_name)
    if macro_id is None:
        macro_id = theme["macro"]
    if macro_id is None:
        raise ValueError(f"Core theme {theme_name} has no macro pairing in config.")

    if disclosure is None:
        disclosure = build_disclosure_share()
    if fred is None:
        fred = load_fred_data()

    disc = _disclosure_series(disclosure, theme_name)
    macro = _macro_series(fred, macro_id)
    paired = _aligned_pair(disc, macro)

    corr_table = cross_correlation_by_lag(
        paired["share_pct"],
        paired["macro_value"],
    )
    peak = best_lag(corr_table)
    distinguishable = leadlag_distinguishable(corr_table, peak["correlation"])

    return {
        "theme": theme_name,
        "macro_id": macro_id,
        "paired_quarters": len(paired),
        "paired": paired,
        "corr_by_lag": corr_table,
        "best_lag": peak["lag"],
        "best_correlation": peak["correlation"],
        "distinguishable": distinguishable,
        "summary": describe_lead_lag(theme_name, macro_id, peak["lag"], corr_table=corr_table),
        "note": leadlag_note(theme_name, macro_id, peak, corr_table, distinguishable),
    }


def precompute_crossover_pairs(
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> dict[str, dict]:
    """Precompute crossover results for every paired core theme."""
    out: dict[str, dict] = {}
    for theme_name in config.crossover_theme_names():
        out[theme_name] = analyze_pair(
            theme_name=theme_name,
            disclosure=disclosure,
            fred=fred,
        )
    return out


if __name__ == "__main__":
    result = analyze_pair()
    print(f"Pair: {result['theme']} vs {result['macro_id']}")
    print(f"Paired quarters: {result['paired_quarters']}")
    print(f"Best lag: {result['best_lag']} quarters")
    print(f"Best correlation: {result['best_correlation']:.3f}")
    print(result["summary"])
    print("\nCorrelation by lag:")
    print(result["corr_by_lag"].to_string(index=False))
