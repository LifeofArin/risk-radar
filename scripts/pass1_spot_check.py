"""Pass 1 spot check: dedup vs document count for one core and one structural phrase."""

from __future__ import annotations

import pandas as pd

import config
from data_edgar import (
    _fetch_search_payload,
    _quarter_calendar,
    _search_filing_dedup_result,
    _search_hit_result,
)

CORE = config.CORE_THEMES[0]
STRUCTURAL = '"liquidity"'


def _raw_document_count(query: str, startdt: str, enddt: str) -> int:
    payload = _fetch_search_payload(query, startdt, enddt, offset=0)
    return int(payload["hits"]["total"]["value"])


def main() -> None:
    calendar = _quarter_calendar()
    recent = [q for q in calendar if q["year"] >= 2024][-5:]

    print("=== Pass 1 spot check (5 recent quarters) ===\n")

    for item in recent:
        q = item["quarter"]
        startdt, enddt = item["startdt"], item["enddt"]

        dedup = _search_filing_dedup_result(CORE["query"], startdt, enddt)
        raw = _raw_document_count(CORE["query"], startdt, enddt)
        struct = _search_hit_result(STRUCTURAL, startdt, enddt)

        if dedup["hits_capped"]:
            print(f"Quarter {q.date()}: core capped, skip dedup check")
            continue

        if dedup["hits"] > raw:
            print(f"STOP: dedup {dedup['hits']} > raw {raw} for {CORE['name']} at {q.date()}")
            raise SystemExit(1)

        share_core = 100.0 * dedup["hits"] / 1  # denom filled below if available
        print(f"Quarter {q.date()}:")
        print(
            f"  core {CORE['name']!r}: hits={dedup['hits']}, raw_docs={raw}, "
            f"hits_method={dedup['hits_method']}, dedup<=raw OK"
        )
        print(
            f"  structural {STRUCTURAL}: hits={struct['hits']}, "
            f"hits_method={struct['hits_method']}, single_page=True"
        )
        print()

    # One detailed row with denominator for most recent uncapped core quarter
    from data_edgar import _load_denominator

    denom = _load_denominator(force_refresh=False)
    item = recent[-1]
    dedup = _search_filing_dedup_result(CORE["query"], item["startdt"], item["enddt"])
    struct = _search_hit_result(STRUCTURAL, item["startdt"], item["enddt"])
    d_row = denom.loc[pd.to_datetime(denom["quarter"]) == item["quarter"]].iloc[0]
    denom_val = int(d_row["denominator"])
    core_share = 100.0 * dedup["hits"] / denom_val
    struct_share = 100.0 * struct["hits"] / denom_val

    print("=== Detailed row (latest quarter in spot window) ===")
    print(
        f"core: theme={CORE['name']!r}, hits={dedup['hits']}, "
        f"hits_method={dedup['hits_method']}, denominator={denom_val}, share={core_share:.2f}%"
    )
    print(
        f"structural: theme={STRUCTURAL!r}, hits={struct['hits']}, "
        f"hits_method={struct['hits_method']}, denominator={denom_val}, share={struct_share:.2f}%"
    )


if __name__ == "__main__":
    main()
