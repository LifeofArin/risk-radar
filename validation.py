"""Out-of-sample event study for stress-language gap vs forward macro outcomes."""

from __future__ import annotations

import numpy as np
import pandas as pd

import config


def classify_gap(gap: float, threshold: float | None = None) -> str:
    """Bucket a stress minus share gap at one quarter."""
    threshold = config.STRESS_LANGUAGE_GAP_WIDE if threshold is None else threshold
    if gap >= threshold:
        return "wide_positive"
    if gap <= -threshold:
        return "wide_negative"
    return "aligned"


def fred_quarterly_levels(fred: pd.DataFrame, series_id: str) -> pd.Series:
    """Quarter-end levels for one FRED series."""
    subset = fred.loc[fred["series_id"] == series_id, ["date", "value"]].copy()
    subset["date"] = pd.to_datetime(subset["date"])
    subset = subset.sort_values("date").drop_duplicates("date", keep="last")
    return subset.set_index("date")["value"].astype(float)


def forward_level_change(
    levels: pd.Series,
    forward_quarters: int | None = None,
) -> pd.Series:
    """
    Level change from quarter t to t + forward_quarters.

    Uses only dates present in the series. Rows without a full forward window are NaN.
    """
    forward_quarters = (
        config.VALIDATION_FORWARD_QUARTERS
        if forward_quarters is None
        else forward_quarters
    )
    ordered = levels.sort_index()
    future = ordered.shift(-forward_quarters)
    return future - ordered


def build_gap_panel(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    theme_name: str | None = None,
    gap_threshold: float | None = None,
) -> pd.DataFrame:
    """
    Quarterly stress, recession share, gap, and bucket.

    Quarters with capped recession numerators are dropped.
    """
    theme_name = theme_name or config.STRESS_LANGUAGE_GAP_THEME
    gap_threshold = (
        config.STRESS_LANGUAGE_GAP_WIDE if gap_threshold is None else gap_threshold
    )

    macro_frame = macro.copy()
    macro_frame["quarter"] = pd.to_datetime(macro_frame["quarter"])

    disc = disclosure.loc[disclosure["theme"] == theme_name].copy()
    disc["quarter"] = pd.to_datetime(disc["quarter"])
    if "hits_capped" in disc.columns:
        disc = disc.loc[~disc["hits_capped"].fillna(False)]

    merged = macro_frame.merge(
        disc[["quarter", "share_pct"]],
        on="quarter",
        how="inner",
    )
    merged = merged.rename(columns={"share_pct": "recession_share"})
    merged["gap"] = merged["stress_score"] - merged["recession_share"]
    merged["bucket"] = merged["gap"].apply(lambda g: classify_gap(float(g), gap_threshold))
    return merged.sort_values("quarter").reset_index(drop=True)


def _one_sample_t_stat(values: pd.Series) -> float | None:
    clean = values.dropna()
    if len(clean) < 2:
        return None
    std = float(clean.std(ddof=1))
    if std == 0.0:
        return None
    return float(clean.mean() / (std / np.sqrt(len(clean))))


def _direction_hit_rate(
    changes: pd.Series,
    expects: str,
) -> float | None:
    clean = changes.dropna()
    if clean.empty:
        return None
    if expects == "widen":
        return float((clean > 0.0).mean())
    if expects == "flatten":
        return float((clean < 0.0).mean())
    return None


def event_study_for_outcome(
    panel: pd.DataFrame,
    forward_change: pd.Series,
    outcome_meta: dict,
) -> dict:
    """Compare forward outcomes across gap buckets vs the full sample baseline."""
    merged = panel.copy()
    merged["quarter"] = pd.to_datetime(merged["quarter"])
    merged = merged.merge(
        forward_change.rename("forward_change"),
        left_on="quarter",
        right_index=True,
        how="inner",
    )
    merged = merged.dropna(subset=["forward_change"])

    baseline_mean = float(merged["forward_change"].mean())
    baseline_n = int(len(merged))
    expects = outcome_meta.get("wide_positive_expects", "")

    buckets: dict[str, dict] = {}
    for bucket_id, bucket_label in config.VALIDATION_BUCKET_LABELS.items():
        subset = merged.loc[merged["bucket"] == bucket_id]
        if subset.empty:
            buckets[bucket_id] = {
                "label": bucket_label,
                "n": 0,
                "mean_forward": None,
                "median_forward": None,
                "diff_vs_baseline": None,
                "t_stat": None,
                "direction_hit_rate": None,
            }
            continue

        mean_forward = float(subset["forward_change"].mean())
        buckets[bucket_id] = {
            "label": bucket_label,
            "n": int(len(subset)),
            "mean_forward": mean_forward,
            "median_forward": float(subset["forward_change"].median()),
            "diff_vs_baseline": mean_forward - baseline_mean,
            "t_stat": _one_sample_t_stat(subset["forward_change"]),
            "direction_hit_rate": (
                _direction_hit_rate(subset["forward_change"], expects)
                if bucket_id == "wide_positive" and expects
                else None
            ),
        }

    return {
        "series_id": outcome_meta["series_id"],
        "label": outcome_meta["label"],
        "forward_label": outcome_meta["forward_label"],
        "unit": outcome_meta["unit"],
        "forward_quarters": config.VALIDATION_FORWARD_QUARTERS,
        "baseline_n": baseline_n,
        "baseline_mean": baseline_mean,
        "buckets": buckets,
        "quarters": merged,
    }


def notable_wide_gap_quarters(panel: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    """Largest positive-gap quarters for the episode table."""
    wide = panel.loc[panel["bucket"] == "wide_positive"].copy()
    if wide.empty:
        return wide
    return wide.sort_values("gap", ascending=False).head(limit)


def interpret_validation_report(report: dict) -> dict:
    """Plain-language read on whether the gap pattern looks tradable."""
    outcomes = report.get("outcomes", [])
    lines: list[str] = []
    verdict = "inconclusive"

    if not outcomes:
        lines.append("Not enough overlapping history to run a gap event study.")
        return {"verdict": verdict, "lines": lines}

    primary = outcomes[0]
    wide = primary["buckets"].get("wide_positive", {})
    wide_n = wide.get("n", 0)
    wide_mean = wide.get("mean_forward")
    wide_t = wide.get("t_stat")
    wide_hit = wide.get("direction_hit_rate")
    baseline_mean = primary.get("baseline_mean")

    lines.append(
        f"We ask a narrow question: when macro stress ran at least "
        f"{config.STRESS_LANGUAGE_GAP_WIDE:.0f} points above recession talk, "
        f"did {primary['label'].lower()} move in a consistent direction over the "
        f"next {config.VALIDATION_FORWARD_QUARTERS} quarters?"
    )

    if wide_n < config.VALIDATION_MIN_BUCKET_N:
        lines.append(
            f"Only {wide_n} wide-gap quarters have a full forward window. "
            "That is too few for a stable trading rule."
        )
        verdict = "too_few_events"
    else:
        direction = primary.get("wide_positive_expects", "move")
        hit_pct = f"{100.0 * wide_hit:.0f}%" if wide_hit is not None else "n/a"
        mean_txt = f"{wide_mean:+.3f}" if wide_mean is not None else "n/a"
        base_txt = f"{baseline_mean:+.3f}" if baseline_mean is not None else "n/a"

        lines.append(
            f"On those {wide_n} quarters, mean forward {primary['forward_label'].lower()} "
            f"was {mean_txt} {primary['unit']} vs {base_txt} {primary['unit']} for all quarters."
        )
        if wide_hit is not None:
            direction_word = "widened" if direction == "widen" else "flattened"
            lines.append(
                f"Spread {direction_word} on {hit_pct} of those episodes "
                "(directional hit rate, not a P&L)."
            )
            if wide_hit < 0.5:
                lines.append(
                    "That hit rate is below a coin flip, so the gap does not support "
                    "a simple directional rule on this outcome."
                )

        significant = wide_t is not None and abs(wide_t) >= config.VALIDATION_SIGNIFICANCE_T
        if wide_hit is not None and wide_hit < 0.5:
            verdict = "hypothesis_not_supported"
        elif significant:
            lines.append(
                "The wide-gap bucket mean is far from zero on this small sample, "
                "but that still does not imply a tradable edge after costs."
            )
            verdict = "weak_signal"
        else:
            lines.append(
                "The difference is not statistically sharp on this sample size. "
                "Treat the gap as a monitor, not a forecast."
            )
            verdict = "not_significant"

    lines.append(config.VALIDATION_DISCLAIMER)
    return {"verdict": verdict, "lines": lines}


def build_validation_report(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> dict:
    """Full gap event study across pre-registered forward outcomes."""
    panel = build_gap_panel(macro, disclosure)
    outcomes = []

    for meta in config.VALIDATION_OUTCOMES:
        levels = fred_quarterly_levels(fred, meta["series_id"])
        forward = forward_level_change(levels)
        study = event_study_for_outcome(panel, forward, meta)
        study["wide_positive_expects"] = meta.get("wide_positive_expects")
        outcomes.append(study)

    interpretation = interpret_validation_report({"outcomes": outcomes})
    episodes = notable_wide_gap_quarters(panel)
    if not episodes.empty and outcomes:
        primary_forward = outcomes[0]["quarters"].set_index("quarter")["forward_change"]
        episodes = episodes.copy()
        episodes["forward_change"] = episodes["quarter"].map(primary_forward)

    return {
        "panel": panel,
        "outcomes": outcomes,
        "interpretation": interpretation,
        "notable_episodes": episodes,
        "gap_threshold": config.STRESS_LANGUAGE_GAP_WIDE,
        "forward_quarters": config.VALIDATION_FORWARD_QUARTERS,
    }


if __name__ == "__main__":
    from data_fred import load_fred_data
    from features import build_features

    features = build_features()
    report = build_validation_report(
        features["macro"],
        features["disclosure"],
        load_fred_data(),
    )
    interp = report["interpretation"]
    print(f"Verdict: {interp['verdict']}\n")
    for line in interp["lines"]:
        print(line)
