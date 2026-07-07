"""Load FRED macro series, cache locally, resample to quarter end."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pandas as pd
import requests

import config


def _cache_path(series_id: str) -> Path:
    return Path(config.DATA_RAW_DIR) / f"fred_{series_id}.parquet"


def _fetch_series_csv(series_id: str) -> pd.DataFrame:
    """Download one FRED series CSV with retries."""
    url = config.FRED_CSV_URL.format(series_id=series_id)
    last_error: Exception | None = None

    for attempt in range(config.FRED_FETCH_MAX_ATTEMPTS):
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            raw = pd.read_csv(io.StringIO(response.text))
            if raw.shape[1] < 2:
                raise ValueError("unexpected CSV shape")

            date_col = raw.columns[0]
            value_col = raw.columns[1]
            frame = raw[[date_col, value_col]].copy()
            frame.columns = ["date", "value"]
            frame["date"] = pd.to_datetime(frame["date"])
            frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
            frame["series_id"] = series_id
            frame = frame.dropna(subset=["value"])
            frame = frame.sort_values("date").reset_index(drop=True)
            return frame
        except Exception as exc:
            last_error = exc
            if attempt < config.FRED_FETCH_MAX_ATTEMPTS - 1:
                time.sleep(config.FRED_FETCH_RETRY_WAIT_SECONDS)

    raise RuntimeError(
        f"Failed to fetch FRED series {series_id} after "
        f"{config.FRED_FETCH_MAX_ATTEMPTS} attempts: {last_error}"
    )


def _resample_quarter_end(frame: pd.DataFrame) -> pd.DataFrame:
    """Take the last observation in each calendar quarter."""
    indexed = frame.set_index("date").sort_index()
    quarterly = indexed["value"].resample("QE").last()
    out = quarterly.to_frame(name="value").reset_index()
    out["series_id"] = frame["series_id"].iloc[0]
    return out.dropna(subset=["value"]).reset_index(drop=True)


def _apply_release_lag(frame: pd.DataFrame, series_id: str) -> pd.DataFrame:
    """
    Push slow series back by their release lag so a quarter end value only uses
    data that was public by then. Market series (T10Y3M, BAA10Y) stay same quarter.

    USREC is left at its true ex-post dates because it only drives the recession
    band backdrop, not the stress score. If USREC is ever used as a feature it must
    carry FRED_USREC_FEATURE_LAG_QUARTERS. See the guard in features.py.
    """
    out = frame.copy()
    lag = config.FRED_RELEASE_LAG_QUARTERS.get(series_id, 0)
    if lag:
        out["value"] = out["value"].shift(lag)
        out = out.dropna(subset=["value"])
    return out.reset_index(drop=True)


def _load_one_series(series_id: str, force_refresh: bool = False) -> pd.DataFrame:
    cache_file = _cache_path(series_id)

    if cache_file.exists() and not force_refresh:
        frame = pd.read_parquet(cache_file)
        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    daily = _fetch_series_csv(series_id)
    quarterly = _resample_quarter_end(daily)
    quarterly = _apply_release_lag(quarterly, series_id)

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    quarterly.to_parquet(cache_file, index=False)
    return quarterly


def load_fred_data(force_refresh: bool = False) -> pd.DataFrame:
    """
    Load every FRED series in config.

    Reads parquet from data/raw when present. Fetches only on a cache miss
    or when force_refresh is True.
    """
    frames = []
    for series_id in config.FRED_SERIES:
        frames.append(_load_one_series(series_id, force_refresh=force_refresh))

    combined = pd.concat(frames, ignore_index=True)
    combined["date"] = pd.to_datetime(combined["date"])
    return combined.sort_values(["series_id", "date"]).reset_index(drop=True)


def print_series_summary(frame: pd.DataFrame) -> None:
    """Print date range per series for a quick sanity check."""
    for series_id in config.FRED_SERIES:
        subset = frame.loc[frame["series_id"] == series_id]
        if subset.empty:
            print(f"{series_id}: no rows")
            continue
        start = subset["date"].min().date()
        end = subset["date"].max().date()
        lag_note = "lagged 1Q" if series_id in config.FRED_LAGGED_SERIES else "same quarter"
        print(f"{series_id}: {start} to {end} ({lag_note}, n={len(subset)})")


if __name__ == "__main__":
    data = load_fred_data()
    print_series_summary(data)
