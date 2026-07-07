"""Pass 1 verification after full hits pull."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
from data_edgar import _hits_cache_path, _load_denominator, _load_hits, load_edgar_data, warn_if_shares_too_high
from features import build_disclosure_share, rank_anxiety_movers


def main() -> None:
    hits = _load_hits(force_refresh=False)
    denom = _load_denominator(force_refresh=False)
    merged = hits.merge(denom[["quarter", "denominator"]], on="quarter", how="left")
    merged["share_pct"] = 100.0 * merged["hits"] / merged["denominator"]

    core_name = config.CORE_THEMES[0]["name"]
    structural = sorted(config.STRUCTURAL_WATCHLIST_PHRASES)[0]
    sample_quarters = sorted(merged["quarter"].unique())[-3:]

    print("=== Pass 1 verification: three sample quarters ===\n")
    for quarter in sample_quarters:
        print(f"Quarter {pd.Timestamp(quarter).date()}:")
        for label, theme in [("core", core_name), ("structural", structural)]:
            row = merged.loc[(merged["theme"] == theme) & (merged["quarter"] == quarter)]
            if row.empty:
                print(f"  {label}: missing")
                continue
            r = row.iloc[0]
            print(
                f"  {label}: theme={r['theme']!r}, hits={int(r['hits'])}, "
                f"hits_method={r['hits_method']}, denominator={int(r['denominator'])}, "
                f"share={r['share_pct']:.2f}%"
            )
        print()

    core_uncapped = merged.loc[
        merged["theme"].isin(config.core_theme_names())
        & (~merged["hits_capped"].fillna(False))
    ]
    over_100 = core_uncapped.loc[core_uncapped["share_pct"] > 100.0]
    print(f"Uncapped core themes over 100% share: {len(over_100)} rows")
    if not over_100.empty:
        print(over_100[["theme", "quarter", "hits", "denominator", "share_pct"]].head())

    disclosure = build_disclosure_share()
    as_of = pd.to_datetime(disclosure["quarter"]).max()
    ranked = rank_anxiety_movers(disclosure, as_of_quarter=as_of)
    print("\n=== Ranked movers (current quarter) ===")
    print(f"As of {as_of.date()}:")
    print(ranked[["theme", "share_pct", "share_change_pp"]].to_string(index=False))
    structural_in = ranked["theme"].isin(config.STRUCTURAL_WATCHLIST_PHRASES).any()
    print(f"\nStructural phrase in movers: {structural_in}")

    print("\n=== Over 60% share check ===")
    edgar = load_edgar_data(force_refresh=False)
    warn_if_shares_too_high(edgar)

    done = hits["hits_method"].notna().sum()
    expected = len(hits)
    print(f"\nCache rows with hits_method: {done} / {len(hits)}")


if __name__ == "__main__":
    main()
