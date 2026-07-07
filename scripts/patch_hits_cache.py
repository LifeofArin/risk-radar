"""Label hits cache rows without re-fetching from EDGAR."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
from data_edgar import (
    _all_themes,
    _disclosure_cache_path,
    _hits_cache_path,
    _quarter_calendar,
)


def print_breakdown(frame: pd.DataFrame, title: str) -> None:
    print(f"\n=== {title} ===")
    print(f"Rows: {len(frame)}")
    with_method = frame.loc[frame["hits_method"].notna()]
    print(f"Rows with hits_method set: {len(with_method)}")

    if "source" not in frame.columns:
        meta = {item["theme"]: item for item in _all_themes()}
        frame = frame.copy()
        frame["source"] = frame["theme"].map(lambda t: meta.get(str(t), {}).get("source", "unknown"))

    grouped = (
        frame.groupby(["source", "hits_method"], dropna=False)
        .size()
        .reset_index(name="rows")
        .sort_values(["source", "hits_method"])
    )
    print("\nBy source and hits_method:")
    print(grouped.to_string(index=False))

    expected_q = len(_quarter_calendar())
    for theme_item in _all_themes():
        if theme_item["source"] != "core":
            continue
        name = theme_item["theme"]
        n = int((frame.loc[(frame["theme"] == name) & (frame["hits_method"] == "filing_dedup")].shape[0]))
        if n:
            print(f"  core {name}: {n}/{expected_q} quarters filing_dedup")


def _rebuild_from_disclosure_and_dedup() -> pd.DataFrame:
    disclosure_path = _disclosure_cache_path()
    hits_path = _hits_cache_path()
    if not disclosure_path.exists():
        raise FileNotFoundError(f"Missing disclosure cache at {disclosure_path}")

    disclosure = pd.read_parquet(disclosure_path)
    disclosure["quarter"] = pd.to_datetime(disclosure["quarter"])

    dedup_rows = pd.DataFrame()
    if hits_path.exists():
        cached = pd.read_parquet(hits_path)
        cached["quarter"] = pd.to_datetime(cached["quarter"])
        dedup_rows = cached.loc[cached["hits_method"] == "filing_dedup"].copy()

    dedup_lookup = {
        (str(r["theme"]), str(r["query"]), pd.Timestamp(r["quarter"])): r
        for _, r in dedup_rows.iterrows()
    }

    structural = config.STRUCTURAL_WATCHLIST_PHRASES
    rows = []
    for theme_item in _all_themes():
        theme_key = theme_item["theme"]
        query = theme_item["query"]
        disc_part = disclosure.loc[disclosure["theme"] == theme_key].copy()
        for _, disc_row in disc_part.iterrows():
            quarter = pd.Timestamp(disc_row["quarter"])
            key = (theme_key, query, quarter)
            dedup = dedup_lookup.get(key)
            if dedup is not None and query not in structural:
                hits_method = "filing_dedup"
                hits = int(dedup["hits"])
                hits_relation = dedup.get("hits_relation", disc_row.get("hits_relation", "eq"))
                hits_capped = bool(dedup.get("hits_capped", disc_row.get("hits_capped", False)))
            else:
                hits_method = "document_count"
                hits = int(disc_row["hits"])
                hits_relation = disc_row.get("hits_relation", "eq")
                hits_capped = bool(disc_row.get("hits_capped", False))

            rows.append(
                {
                    "theme": theme_key,
                    "query": query,
                    "source": theme_item["source"],
                    "group": theme_item["group"],
                    "quarter": quarter,
                    "hits": hits,
                    "hits_relation": hits_relation,
                    "hits_capped": hits_capped,
                    "hits_method": hits_method,
                }
            )

    frame = pd.DataFrame(rows)
    frame = frame.drop_duplicates(subset=["theme", "query", "quarter"], keep="last")
    return frame.sort_values(["theme", "quarter"]).reset_index(drop=True)


def patch_hits_cache() -> pd.DataFrame:
    existing = pd.read_parquet(_hits_cache_path()) if _hits_cache_path().exists() else pd.DataFrame()
    if not existing.empty:
        print_breakdown(existing, "Current hits cache")

    frame = _rebuild_from_disclosure_and_dedup()
    print_breakdown(frame, "Rebuilt hits cache")

    expected = len(_all_themes()) * len(_quarter_calendar())
    if len(frame) < expected:
        print(f"\nWarning: rebuilt cache has {len(frame)} rows, expected up to {expected}.")

    cache_file = _hits_cache_path()
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(cache_file, index=False)
    print(f"\nWrote {cache_file}")
    return frame


if __name__ == "__main__":
    patch_hits_cache()
