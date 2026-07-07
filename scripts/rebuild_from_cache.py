"""Rebuild disclosure and features after hits cache patch, no network calls."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

import config
from data_edgar import _disclosure_cache_path, _hits_cache_path, _load_denominator
from features import build_features


def main() -> None:
    print("Rebuilding edgar_disclosure from hits cache (offline)...")
    hits_path = _hits_cache_path()
    if not hits_path.exists():
        raise FileNotFoundError(f"Missing hits cache at {hits_path}")
    hits = pd.read_parquet(hits_path)
    hits["quarter"] = pd.to_datetime(hits["quarter"])
    denom = _load_denominator(force_refresh=False)
    frame = hits.merge(denom[["quarter", "denominator"]], on="quarter", how="left")
    cols = ["theme", "quarter", "hits", "denominator", "hits_relation", "hits_capped"]
    if "hits_method" in hits.columns:
        cols.append("hits_method")
    frame = frame[cols].sort_values(["theme", "quarter"]).reset_index(drop=True)
    out = _disclosure_cache_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(out, index=False)
    print(f"Wrote {out} ({len(frame)} rows)")

    print("Rebuilding features from raw caches...")
    build_features(force_refresh=True)
    print("Done.")


if __name__ == "__main__":
    main()
