"""Self check for filing dedup and structural phrase exclusion."""

from __future__ import annotations

import pandas as pd

import config
from data_edgar import (
    _hits_cache_path,
    _load_denominator,
    _quarter_calendar,
    _search_theme_hits,
)
from features import build_disclosure_share, rank_anxiety_movers


def _limited_demo_hits() -> pd.DataFrame:
    """Fetch three 2024 quarters for one core and one structural phrase."""
    calendar = [q for q in _quarter_calendar() if q["year"] == 2024 and q["qtr"] <= 3]
    core = config.CORE_THEMES[0]
    structural = sorted(config.STRUCTURAL_WATCHLIST_PHRASES)[0]
    rows = []
    for item in calendar:
        for theme_name, query in [(core["name"], core["query"]), (structural, structural)]:
            result = _search_theme_hits(query, item["startdt"], item["enddt"])
            rows.append(
                {
                    "theme": theme_name,
                    "query": query,
                    "quarter": item["quarter"],
                    "hits": result["hits"],
                    "hits_method": result["hits_method"],
                }
            )
    return pd.DataFrame(rows)


def _hits_for_check() -> pd.DataFrame:
    cache_file = _hits_cache_path()
    if cache_file.exists():
        hits = pd.read_parquet(cache_file)
        if "hits_method" in hits.columns and hits["hits_method"].notna().any():
            hits["quarter"] = pd.to_datetime(hits["quarter"])
            return hits
    print("(No hits_method cache yet, running limited live demo fetch for 2024 Q1-Q3)")
    return _limited_demo_hits()


def _print_hits_samples(hits: pd.DataFrame, denom: pd.DataFrame, n: int = 3) -> None:
    merged = hits.merge(denom[["quarter", "denominator"]], on="quarter", how="left")
    merged["share_pct"] = 100.0 * merged["hits"] / merged["denominator"]

    core_name = config.CORE_THEMES[0]["name"]
    structural = sorted(config.STRUCTURAL_WATCHLIST_PHRASES)[0]
    sample_quarters = sorted(merged["quarter"].unique())[-n:]

    print("=== 1. Sample quarters (theme, hits, hits_method, denominator, share) ===")
    for quarter in sample_quarters:
        print(f"\nQuarter {pd.Timestamp(quarter).date()}:")
        core_row = merged.loc[
            (merged["theme"] == core_name) & (merged["quarter"] == quarter)
        ]
        struct_row = merged.loc[
            (merged["theme"] == structural) & (merged["quarter"] == quarter)
        ]
        for label, part in [("core", core_row), ("structural", struct_row)]:
            if part.empty:
                print(f"  {label}: no row")
                continue
            row = part.iloc[0]
            print(
                f"  {label}: theme={row['theme']!r}, hits={int(row['hits'])}, "
                f"hits_method={row['hits_method']}, "
                f"denominator={int(row['denominator'])}, "
                f"share={row['share_pct']:.2f}%"
            )


def _print_movers(disclosure: pd.DataFrame) -> None:
    as_of = pd.to_datetime(disclosure["quarter"]).max()
    ranked = rank_anxiety_movers(disclosure, as_of_quarter=as_of)
    print("\n=== 2. Ranked movers for current quarter ===")
    print(f"As of {pd.Timestamp(as_of).date()}:")
    if ranked.empty:
        print("  (empty)")
    else:
        print(ranked[["theme", "share_pct", "share_change_pp"]].to_string(index=False))
    structural_hits = ranked["theme"].isin(config.STRUCTURAL_WATCHLIST_PHRASES).any()
    print(f"Structural phrase in movers: {structural_hits}")


def main() -> None:
    hits = _hits_for_check()
    denom = _load_denominator(force_refresh=False)
    _print_hits_samples(hits, denom)
    try:
        disclosure = build_disclosure_share()
    except Exception:
        merged = hits.merge(denom[["quarter", "denominator"]], on="quarter", how="left")
        merged["share_pct"] = 100.0 * merged["hits"] / merged["denominator"]
        disclosure = merged
    _print_movers(disclosure)


if __name__ == "__main__":
    main()
