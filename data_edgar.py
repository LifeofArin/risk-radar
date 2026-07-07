"""Load SEC EDGAR filing phrase counts by quarter, cache locally."""

from __future__ import annotations

import random
import re
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import config


def _raw_dir() -> Path:
    return Path(config.DATA_RAW_DIR)


def _disclosure_cache_path() -> Path:
    return _raw_dir() / config.EDGAR_DISCLOSURE_CACHE


def _denominator_cache_path() -> Path:
    return _raw_dir() / config.EDGAR_DENOMINATOR_CACHE


def _hits_cache_path() -> Path:
    return _raw_dir() / config.EDGAR_HITS_CACHE


def _quarter_calendar() -> list[dict]:
    """Quarter end dates and filing date windows from config start year to now."""
    start = pd.Timestamp(year=config.EDGAR_START_YEAR, month=1, day=1)
    end = pd.Timestamp.today().to_period("Q").end_time.normalize()
    quarters = pd.period_range(start=start, end=end, freq="Q")

    rows = []
    for period in quarters:
        rows.append(
            {
                "quarter": period.end_time.normalize(),
                "year": int(period.year),
                "qtr": int(period.quarter),
                "startdt": period.start_time.date().isoformat(),
                "enddt": period.end_time.date().isoformat(),
            }
        )
    return rows


def _all_themes() -> list[dict]:
    """Core themes and watchlist phrases from config."""
    themes = []
    for item in config.CORE_THEMES:
        themes.append(
            {
                "theme": item["name"],
                "query": item["query"],
                "source": "core",
                "group": None,
            }
        )

    for group_name, queries in config.WATCHLIST.items():
        for query in queries:
            themes.append(
                {
                    "theme": query,
                    "query": query,
                    "source": "watchlist",
                    "group": group_name,
                }
            )
    return themes


def _headers() -> dict[str, str]:
    return {"User-Agent": config.EDGAR_USER_AGENT}


def _sleep_between_calls() -> None:
    time.sleep(config.EDGAR_RATE_LIMIT_SECONDS)


EFTS_PAGE_SIZE = 100
EFTS_MAX_OFFSET = 9900


def _fetch_search_payload(query: str, startdt: str, enddt: str, offset: int = 0) -> dict:
    """Call EDGAR full text search and return the JSON payload."""
    params = {
        "q": query,
        "forms": config.EDGAR_FORMS,
        "dateRange": config.EDGAR_DATE_RANGE,
        "startdt": startdt,
        "enddt": enddt,
        "from": offset,
    }
    last_error: Exception | None = None

    # Exponential backoff with jitter. EDGAR returns sporadic 500s on a request
    # that succeeds moments later, so a fixed wait is not enough for a long run.
    for attempt in range(config.EDGAR_FETCH_MAX_ATTEMPTS):
        try:
            response = requests.get(
                config.EDGAR_BASE_URL,
                params=params,
                headers=_headers(),
                timeout=30,
            )
            if response.status_code == 200:
                return response.json()
            if response.status_code >= 500:
                wait = (2 ** attempt) + random.uniform(0, 0.5)
                print(
                    f"EDGAR {response.status_code} on attempt {attempt + 1}, "
                    f"waiting {wait:.1f}s, query={query!r} {startdt}..{enddt}"
                )
                time.sleep(wait)
                continue
            response.raise_for_status()
        except Exception as exc:
            last_error = exc
            if attempt < config.EDGAR_FETCH_MAX_ATTEMPTS - 1:
                wait = (2 ** attempt) + random.uniform(0, 0.5)
                print(
                    f"EDGAR error on attempt {attempt + 1}: {exc}, "
                    f"waiting {wait:.1f}s"
                )
                time.sleep(wait)

    raise RuntimeError(
        f"Failed EDGAR search for query {query!r}, "
        f"{startdt} to {enddt}, offset {offset}, "
        f"after {config.EDGAR_FETCH_MAX_ATTEMPTS} attempts: "
        f"{last_error}"
    )


def _filing_id_from_hit(hit: dict) -> str | None:
    """Best filing key from one EFTS hit."""
    source = hit.get("_source") or {}
    adsh = source.get("adsh")
    if adsh:
        return str(adsh)
    entity_id = source.get("entity_id")
    if entity_id:
        return str(entity_id)
    hit_id = hit.get("_id")
    if isinstance(hit_id, str) and ":" in hit_id:
        return hit_id.split(":", 1)[0]
    ciks = source.get("ciks") or []
    if ciks:
        return str(ciks[0])
    return None


def _search_hit_result(query: str, startdt: str, enddt: str) -> dict:
    """Return document hit count plus cap metadata for structural phrases."""
    payload = _fetch_search_payload(query, startdt, enddt, offset=0)
    total = payload["hits"]["total"]
    relation = total.get("relation", "eq")
    value = int(total["value"])
    capped = relation == "gte"
    return {
        "hits": value,
        "hits_relation": relation,
        "hits_capped": capped,
        "hits_method": "document_count",
    }


def _payload_has_hits(payload: dict) -> bool:
    """True when the EFTS body contains a normal hits block."""
    hits = payload.get("hits")
    return isinstance(hits, dict) and "hits" in hits


def _search_filing_dedup_result(query: str, startdt: str, enddt: str) -> dict:
    """Page EFTS and count unique filings for one phrase and quarter."""
    filings: set[str] = set()
    offset = 0
    relation = "eq"
    total_value = 0
    capped = False

    while offset <= EFTS_MAX_OFFSET:
        payload = _fetch_search_payload(query, startdt, enddt, offset=offset)
        if not _payload_has_hits(payload):
            capped = True
            relation = "gte"
            break

        total = payload["hits"]["total"]
        relation = total.get("relation", "eq")
        total_value = int(total["value"])
        capped = relation == "gte"

        page_hits = payload["hits"]["hits"]
        if not page_hits:
            break

        for hit in page_hits:
            filing_id = _filing_id_from_hit(hit)
            if filing_id:
                filings.add(filing_id)

        if len(page_hits) < EFTS_PAGE_SIZE:
            break
        if capped and offset + EFTS_PAGE_SIZE >= config.EDGAR_HIT_CAP:
            break
        if not capped and offset + EFTS_PAGE_SIZE >= total_value:
            break
        if offset >= EFTS_MAX_OFFSET:
            capped = True
            relation = "gte"
            break

        offset += EFTS_PAGE_SIZE
        _sleep_between_calls()

    if capped:
        relation = "gte"

    return {
        "hits": len(filings),
        "hits_relation": relation,
        "hits_capped": capped,
        "hits_method": "filing_dedup",
    }


def _month_windows(startdt: str, enddt: str) -> list[tuple[str, str]]:
    """Split a date range into calendar month windows clipped to the range."""
    start = pd.Timestamp(startdt)
    end = pd.Timestamp(enddt)
    windows: list[tuple[str, str]] = []
    cursor = start
    while cursor <= end:
        month_end = cursor + pd.offsets.MonthEnd(0)
        w_end = min(month_end, end)
        windows.append((cursor.date().isoformat(), w_end.date().isoformat()))
        cursor = w_end + pd.Timedelta(days=1)
    return windows


def _biweekly_windows(startdt: str, enddt: str) -> list[tuple[str, str]]:
    """Split a date range into roughly two week windows clipped to the range."""
    start = pd.Timestamp(startdt)
    end = pd.Timestamp(enddt)
    windows: list[tuple[str, str]] = []
    cursor = start
    while cursor <= end:
        w_end = min(cursor + pd.Timedelta(days=13), end)
        windows.append((cursor.date().isoformat(), w_end.date().isoformat()))
        cursor = w_end + pd.Timedelta(days=1)
    return windows


def _exact_count_by_split(query, startdt, enddt, base_fn, depth: int = 0) -> dict:
    """
    Return an exact count for one phrase and window.

    EDGAR caps any count at 10000 and flags relation gte. When that happens we
    split the window (months, then about two weeks) and sum the sub counts.
    A filing has one filing date, so it lands in exactly one window. Summing
    disjoint windows gives an exact total. We never return a capped number.
    """
    result = base_fn(query, startdt, enddt)
    if not result["hits_capped"]:
        return result

    if depth == 0:
        sub_windows = _month_windows(startdt, enddt)
    elif depth == 1:
        sub_windows = _biweekly_windows(startdt, enddt)
    else:
        raise RuntimeError(
            f"EDGAR count still capped after a two week split for {query!r} "
            f"{startdt}..{enddt}. Do not use a capped number."
        )

    if len(sub_windows) <= 1:
        raise RuntimeError(
            f"Cannot split window further for {query!r} {startdt}..{enddt}, "
            f"count is still capped."
        )

    warnings.warn(
        f"EDGAR cap hit for {query!r} {startdt}..{enddt}, splitting into "
        f"{len(sub_windows)} windows at depth {depth}."
    )
    print(
        f"EDGAR split: {query!r} {startdt}..{enddt} -> "
        f"{len(sub_windows)} windows (depth {depth})"
    )

    total = 0
    method = result["hits_method"]
    for sub_start, sub_end in sub_windows:
        sub = _exact_count_by_split(query, sub_start, sub_end, base_fn, depth + 1)
        total += sub["hits"]
        _sleep_between_calls()

    return {
        "hits": total,
        "hits_relation": "eq",
        "hits_capped": False,
        "hits_method": f"{method}_split",
    }


def _search_theme_hits(query: str, startdt: str, enddt: str) -> dict:
    """
    Count filings for a phrase in a quarter, never returning a capped number.

    Structural boilerplate phrases use a plain document count. Everything else
    dedups to unique filings. Both are wrapped so a capped quarter splits into
    months, then two weeks, and the exact sub counts are summed.
    """
    if query in config.STRUCTURAL_WATCHLIST_PHRASES:
        return _exact_count_by_split(query, startdt, enddt, _search_hit_result)
    return _exact_count_by_split(query, startdt, enddt, _search_filing_dedup_result)


_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def _parse_form_idx_line(line: str) -> tuple[str, str] | None:
    """Parse one form.idx row into form type and filing date."""
    stripped = line.strip()
    if not stripped or stripped.startswith("-"):
        return None
    form_type = stripped[:12].strip()
    date_match = _DATE_RE.search(stripped)
    if not date_match:
        return None
    return form_type, date_match.group(1)


def _count_forms_in_index(text: str, startdt: str, enddt: str) -> int:
    """Count exact 10-K and 10-Q filings in a form.idx file for the date window."""
    count = 0
    for line in text.splitlines():
        parsed = _parse_form_idx_line(line)
        if parsed is None:
            continue
        form_type, date_filed = parsed
        if form_type not in config.EDGAR_FORM_TYPES_EXACT:
            continue
        if startdt <= date_filed <= enddt:
            count += 1
    return count


def _fetch_form_index_count(year: int, qtr: int, startdt: str, enddt: str) -> int:
    """Download the quarterly form index and count 10-K and 10-Q filings."""
    url = config.EDGAR_FORM_INDEX_URL.format(year=year, qtr=qtr)
    last_error: Exception | None = None

    for attempt in range(config.EDGAR_FETCH_MAX_ATTEMPTS):
        try:
            response = requests.get(url, headers=_headers(), timeout=120)
            response.raise_for_status()
            return _count_forms_in_index(response.text, startdt, enddt)
        except Exception as exc:
            last_error = exc
            if attempt < config.EDGAR_FETCH_MAX_ATTEMPTS - 1:
                time.sleep(config.EDGAR_FETCH_RETRY_WAIT_SECONDS)

    raise RuntimeError(
        f"Failed form index fetch for {year} QTR{qtr} after "
        f"{config.EDGAR_FETCH_MAX_ATTEMPTS} attempts: {last_error}"
    )


def _load_denominator(force_refresh: bool = False) -> pd.DataFrame:
    """True 10-K and 10-Q filing counts from the SEC quarterly form index."""
    cache_file = _denominator_cache_path()
    quarters = _quarter_calendar()

    if cache_file.exists() and not force_refresh:
        frame = pd.read_parquet(cache_file)
        frame["quarter"] = pd.to_datetime(frame["quarter"])
        if "source" in frame.columns and frame["source"].eq("form_index").all():
            cached_quarters = set(frame["quarter"])
            missing = [q for q in quarters if q["quarter"] not in cached_quarters]
            if not missing:
                return frame.sort_values("quarter").reset_index(drop=True)
        else:
            missing = quarters
            frame = pd.DataFrame(columns=["quarter", "denominator", "source"])
    else:
        frame = pd.DataFrame(columns=["quarter", "denominator", "source"])
        missing = quarters

    rows = []
    for item in missing:
        count = _fetch_form_index_count(
            item["year"],
            item["qtr"],
            item["startdt"],
            item["enddt"],
        )
        rows.append(
            {
                "quarter": item["quarter"],
                "denominator": count,
                "source": "form_index",
            }
        )
        _sleep_between_calls()

    if rows:
        frame = pd.concat([frame, pd.DataFrame(rows)], ignore_index=True)
        frame["quarter"] = pd.to_datetime(frame["quarter"])
        frame = frame.drop_duplicates(subset=["quarter"], keep="last")
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        frame.sort_values("quarter").to_parquet(cache_file, index=False)

    return frame.sort_values("quarter").reset_index(drop=True)


def _infer_hit_cap_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Backfill relation fields from cached hit counts when the API was not re-run."""
    out = frame.copy()
    capped = out["hits"] >= config.EDGAR_HIT_CAP
    out["hits_capped"] = capped
    out["hits_relation"] = np.where(capped, "gte", "eq")
    return out


def _hits_schema_current(frame: pd.DataFrame) -> bool:
    needed = {"hits_relation", "hits_capped", "hits_method"}
    return needed.issubset(set(frame.columns))


def _cached_hit_keys(frame: pd.DataFrame) -> set[tuple]:
    if frame.empty or "hits_method" not in frame.columns:
        return set()
    done = frame.loc[frame["hits_method"].notna()]
    if done.empty:
        return set()
    return set(zip(done["theme"], done["query"], done["quarter"]))


def _load_hits(force_refresh: bool = False) -> pd.DataFrame:
    cache_file = _hits_cache_path()
    themes = _all_themes()
    quarters = _quarter_calendar()

    expected_keys = {
        (theme["theme"], theme["query"], item["quarter"])
        for theme in themes
        for item in quarters
    }

    if cache_file.exists() and not force_refresh:
        frame = pd.read_parquet(cache_file)
        frame["quarter"] = pd.to_datetime(frame["quarter"])
        if not _hits_schema_current(frame):
            if "hits_method" not in frame.columns:
                frame["hits_method"] = pd.NA
            if "hits_relation" not in frame.columns or "hits_capped" not in frame.columns:
                frame = _infer_hit_cap_columns(frame)
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            frame.sort_values(["theme", "quarter"]).to_parquet(cache_file, index=False)
        cached_keys = _cached_hit_keys(frame)
        todo = expected_keys - cached_keys
        if not todo:
            return frame.sort_values(["theme", "quarter"]).reset_index(drop=True)
    else:
        frame = pd.DataFrame(
            columns=[
                "theme",
                "query",
                "source",
                "group",
                "quarter",
                "hits",
                "hits_relation",
                "hits_capped",
                "hits_method",
            ]
        )
        todo = expected_keys

    quarter_lookup = {item["quarter"]: item for item in quarters}
    theme_lookup = {(t["theme"], t["query"]): t for t in themes}

    for theme_name, query, quarter_end in sorted(todo, key=lambda x: (x[0], x[2])):
        window = quarter_lookup[quarter_end]
        meta = theme_lookup[(theme_name, query)]
        result = _search_theme_hits(query, window["startdt"], window["enddt"])
        row = pd.DataFrame(
            [
                {
                    "theme": theme_name,
                    "query": query,
                    "source": meta["source"],
                    "group": meta["group"],
                    "quarter": quarter_end,
                    "hits": result["hits"],
                    "hits_relation": result["hits_relation"],
                    "hits_capped": result["hits_capped"],
                    "hits_method": result["hits_method"],
                }
            ]
        )
        frame = pd.concat([frame, row], ignore_index=True)
        frame["quarter"] = pd.to_datetime(frame["quarter"])
        frame = frame.drop_duplicates(subset=["theme", "query", "quarter"], keep="last")
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        frame.sort_values(["theme", "quarter"]).to_parquet(cache_file, index=False)
        _sleep_between_calls()

    return frame.reset_index(drop=True)


def load_edgar_data(force_refresh: bool = False) -> pd.DataFrame:
    """
    Load EDGAR phrase counts for every core and watchlist theme by quarter.

    Reads parquet cache when present. Fetches only missing hit rows on each
    pull. When force_refresh is True, rebuilds the disclosure parquet from
    cached hits and optionally refreshes the form index denominator. It does
    not wipe the hits cache.
    """
    final_cache = _disclosure_cache_path()
    expected_rows = len(_all_themes()) * len(_quarter_calendar())

    if final_cache.exists() and not force_refresh:
        frame = pd.read_parquet(final_cache)
        frame["quarter"] = pd.to_datetime(frame["quarter"])
        has_form_denom = _denominator_cache_path().exists()
        if len(frame) >= expected_rows and has_form_denom and "hits_capped" in frame.columns:
            if "hits_method" not in frame.columns:
                pass
            else:
                denom = _load_denominator(force_refresh=False)
                if "source" in denom.columns and denom["source"].eq("form_index").all():
                    return frame.sort_values(["theme", "quarter"]).reset_index(drop=True)

    denom = _load_denominator(force_refresh=force_refresh)
    hits = _load_hits(force_refresh=False)
    frame = hits.merge(denom[["quarter", "denominator"]], on="quarter", how="left")
    cols = ["theme", "quarter", "hits", "denominator", "hits_relation", "hits_capped"]
    if "hits_method" in hits.columns:
        cols.append("hits_method")
    frame = frame[cols]
    frame = frame.sort_values(["theme", "quarter"]).reset_index(drop=True)

    final_cache.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(final_cache, index=False)
    return frame


def print_spot_checks(frame: pd.DataFrame, n: int = 3) -> None:
    """Print sample quarters with numerator, denominator, and share."""
    sample_quarters = sorted(frame["quarter"].unique())[-n:]
    print(f"Themes: {frame['theme'].nunique()}, quarters: {frame['quarter'].nunique()}")
    capped = frame.loc[frame["hits_capped"] == True]
    if not capped.empty:
        print(f"Capped numerators (gte): {len(capped)} theme-quarter rows")
        print(capped[["theme", "quarter", "hits", "hits_relation"]].head(5).to_string(index=False))
    else:
        print("Capped numerators (gte): none")

    for quarter in sample_quarters:
        subset = frame.loc[frame["quarter"] == quarter].head(3)
        print(f"\nQuarter {pd.Timestamp(quarter).date()}:")
        for _, row in subset.iterrows():
            share = 100.0 * row["hits"] / row["denominator"] if row["denominator"] else 0.0
            cap_flag = " CAPPED" if row.get("hits_capped") else ""
            print(
                f"  {row['theme']}: hits={int(row['hits'])}, "
                f"denom={int(row['denominator'])}, share={share:.2f}%{cap_flag}"
            )


def warn_if_shares_too_high(frame: pd.DataFrame) -> None:
    """Warn when any core theme share exceeds the plausibility threshold."""
    core_names = {item["name"] for item in config.CORE_THEMES}
    valid = frame.loc[
        frame["theme"].isin(core_names)
        & (frame["denominator"] > 0)
        & (~frame["hits_capped"])
    ].copy()
    valid["share_pct"] = 100.0 * valid["hits"] / valid["denominator"]
    high = valid.loc[
        (valid["share_pct"] > 100.0)
        | (
            (valid["share_pct"] > config.SHARE_WARN_THRESHOLD_PCT)
            & (valid["denominator"] >= config.EDGAR_HIT_CAP)
        )
    ]
    if high.empty:
        print(
            f"Share check (core themes): no rows above {config.SHARE_WARN_THRESHOLD_PCT:.0f}% "
            f"(max share {valid['share_pct'].max():.2f}%)"
        )
        return

    msg = (
        f"{len(high)} core theme rows have share above {config.SHARE_WARN_THRESHOLD_PCT:.0f}%. "
        f"Check the denominator, or confirm the phrase is broad enough to hit most filings."
    )
    warnings.warn(msg)
    print("WARNING:", msg)
    print(high[["theme", "quarter", "hits", "denominator", "share_pct"]].head(10).to_string(index=False))


def hand_check_quarter(frame: pd.DataFrame, theme: str, quarter_end: str) -> None:
    """Print one row for manual comparison against the EDGAR website."""
    quarter_ts = pd.Timestamp(quarter_end)
    row = frame.loc[
        (frame["theme"] == theme) & (pd.to_datetime(frame["quarter"]) == quarter_ts)
    ]
    if row.empty:
        print(f"No row for {theme} at {quarter_end}")
        return
    row = row.iloc[0]
    share = 100.0 * row["hits"] / row["denominator"]
    print(f"\nHand check: {theme} at {quarter_end}")
    print(f"  Our hits: {int(row['hits'])} (relation={row['hits_relation']})")
    print(f"  Our denominator (form index): {int(row['denominator'])}")
    print(f"  Our share: {share:.2f}%")
    print("  Compare hits on https://www.sec.gov/edgar/search/ with the same query and dates.")


if __name__ == "__main__":
    print("Loading denominator from SEC form index (cached after first run)...")
    denom = _load_denominator(force_refresh=False)
    print(f"Denominator quarters: {len(denom)}")
    print(denom.tail(3).to_string(index=False))

    print("\nBuilding disclosure table from cache where possible...")
    data = load_edgar_data(force_refresh=False)
    print_spot_checks(data)
    warn_if_shares_too_high(data)
    hand_check_quarter(data, "Recession", "2024-12-31")
