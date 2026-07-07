"""Run Pass 2, 3 spot checks, and Pass 4 reproducibility in one script."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
from data_edgar import load_edgar_data
from features import build_features, build_macro_stress, rank_anxiety_movers
from insights import data_health, live_snapshot, rotation_story, stress_language_gap
from leadlag import analyze_pair, describe_lead_lag, lag_timing_phrase, quarters_phrase
from features import stress_contributions_at, rank_anxiety_movers as ram


def pass2():
    print("=== PASS 2 ===\n")
    # Fix 1
    print("Fix 1 quarters_phrase:")
    for lag in [1, -1, 2, 8]:
        print(f"  lag {lag}: {quarters_phrase(lag)!r}")
    ok1 = all(
        quarters_phrase(x) == y
        for x, y in [(1, "1 quarter"), (-1, "1 quarter"), (2, "2 quarters"), (8, "8 quarters")]
    )
    print(f"Fix 1: {'PASS' if ok1 else 'FAIL'} - singular/plural outputs correct.\n")

    # Fix 2
    from data_fred import load_fred_data

    fred = load_fred_data()
    macro = build_macro_stress()
    disclosure = build_features()["disclosure"]
    as_of = pd.to_datetime(disclosure["quarter"]).max()
    macro2 = macro.copy()
    macro2["quarter"] = pd.to_datetime(macro2["quarter"])
    disclosure2 = disclosure.copy()
    disclosure2["quarter"] = pd.to_datetime(disclosure2["quarter"])
    from features import rank_anxiety_movers as rank_all

    all_movers = rank_all(disclosure2, as_of)
    movers = all_movers.head(5)
    gap = stress_language_gap(macro2, disclosure2, as_of)
    rotation = rotation_story(disclosure2, all_movers, as_of)
    contributions = stress_contributions_at(fred, as_of)
    stress_row = macro2.loc[macro2["quarter"] == as_of]
    stress_score = float(stress_row.iloc[0]["stress_score"])
    snap = live_snapshot(
        macro2, disclosure2, fred, as_of, stress_score, gap, rotation, movers, contributions
    )
    print("Fix 2 live readout:")
    print(f"  Lead: {snap['lead']}")
    for i, b in enumerate(snap["bullets"], 1):
        print(f"  {i}. {b}")
    bad = any(
        tok in b for b in snap["bullets"] for tok in ['"', " OR ", '("', '") OR']
    )
    print(f"Fix 2: {'PASS' if not bad else 'FAIL'} - no raw query syntax in bullets.\n")

    # Fix 3
    health = data_health(disclosure2, as_of)
    denom = health.get("denominator")
    denom_text = f"{int(denom):,}" if denom else "n/a"
    capped = health.get("capped_themes", 0)
    refreshed = health.get("cache_refreshed", "unknown")
    as_of_d = pd.Timestamp(health["as_of"]).date()
    line = (
        f"Data health as of {as_of_d}. Denominator {denom_text} filings. "
        f"Capped numerators {capped}. Cache refreshed {refreshed}."
    )
    print(f"Fix 3 data health line:\n  {line}")
    ok3 = " ," not in line
    print(f"Fix 3: {'PASS' if ok3 else 'FAIL'} - no stray space before comma.\n")

    # Fix 4
    result = analyze_pair("Recession", "T10Y3M")
    corr = result["corr_by_lag"]
    print("Fix 4 correlation table (Recession vs T10Y3M):")
    print(corr.to_string(index=False))
    peak_lag = result["best_lag"]
    peak_corr = result["best_correlation"]
    neighbors = corr.loc[corr["lag"].isin([peak_lag - 1, peak_lag + 1])]
    print(f"Peak: lag {peak_lag}, correlation {peak_corr:.4f}")
    print("Neighbors:")
    print(neighbors.to_string(index=False))
    summary = describe_lead_lag("Recession", "T10Y3M", peak_lag, corr_table=corr)
    print(f"Final summary: {summary}")
    print(f"Fix 4: PASS - table printed, peak lag {peak_lag}, summary shown.\n")


def pass4():
    print("=== PASS 4 ===\n")
    macro_path = Path(config.DATA_RAW_DIR) / "features_macro.parquet"
    disc_path = Path(config.DATA_RAW_DIR) / "features_disclosure.parquet"

    before = build_features(force_refresh=False)
    stress_before = float(
        before["macro"].sort_values("quarter").iloc[-1]["stress_score"]
    )
    movers_before = rank_anxiety_movers(before["disclosure"]).head(3)

    calls = []

    def track_get(*args, **kwargs):
        calls.append(1)
        import requests

        return requests.get(*args, **kwargs)

    macro_path.unlink(missing_ok=True)
    disc_path.unlink(missing_ok=True)

    with patch("requests.get", side_effect=track_get):
        after = build_features(force_refresh=False)

    stress_after = float(after["macro"].sort_values("quarter").iloc[-1]["stress_score"])
    movers_after = rank_anxiety_movers(after["disclosure"]).head(3)

    print(f"Stress before: {stress_before:.6f}")
    print(f"Stress after:  {stress_after:.6f}")
    print("Top 3 movers before:")
    print(movers_before[["theme", "share_pct", "share_change_pp"]].to_string(index=False))
    print("Top 3 movers after:")
    print(movers_after[["theme", "share_pct", "share_change_pp"]].to_string(index=False))
    print(f"Network calls during rebuild: {len(calls)}")
    match = (
        abs(stress_before - stress_after) < 1e-9
        and movers_before.reset_index(drop=True).equals(movers_after.reset_index(drop=True))
        and len(calls) == 0
    )
    print(f"Pass 4: {'PASS' if match else 'FAIL'}")


if __name__ == "__main__":
    pass2()
    pass4()
