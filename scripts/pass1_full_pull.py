"""Full EDGAR hits pull with filing dedup. Resumable via edgar_hits.parquet."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data_edgar import _all_themes, _hits_cache_path, _load_hits, _quarter_calendar


def main() -> None:
    themes = len(_all_themes())
    quarters = len(_quarter_calendar())
    total = themes * quarters
    print(f"Starting full hits pull: {themes} themes x {quarters} quarters = {total} rows")
    print(f"Cache path: {_hits_cache_path()}")
    print("Structural phrases use document_count. All others use filing_dedup with paging.")
    est_min = total * 3 * 0.15 / 60
    print(f"Rough floor estimate: {est_min:.0f} minutes (more with paging on heavy phrases)")
    start = time.time()
    _load_hits(force_refresh=False)
    elapsed = time.time() - start
    print(f"Pull finished in {elapsed / 60:.1f} minutes")


if __name__ == "__main__":
    main()
