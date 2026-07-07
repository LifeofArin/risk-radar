"""DuckDB SQL layer for Risk Radar.

The feature table the model reads is built by a SQL join over cached parquet,
not a pandas merge. DuckDB queries parquet directly without loading the files
into memory first, so the same code scales to longer histories or more themes.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

import config
from data_fred import load_fred_data
from features import _macro_z_frame, build_features, build_macro_stress


def _processed_dir() -> Path:
    return Path(config.DATA_PROCESSED_DIR)


def _macro_features_path() -> Path:
    return _processed_dir() / "macro_features.parquet"


def _disclosure_features_path() -> Path:
    return Path(config.DATA_RAW_DIR) / config.FEATURES_DISCLOSURE_CACHE


def materialize_macro_features(fred: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Write the macro feature parquet: expanding z scores per input plus the
    stress score, one row per quarter. These are the no lookahead inputs the
    model and the SQL join read.
    """
    if fred is None:
        fred = load_fred_data()

    z_frame = _macro_z_frame(fred).copy()
    rename = {sid: config.macro_z_column(sid) for sid in config.STRESS_MACRO_SERIES}
    z_frame = z_frame.rename(columns=rename)

    stress = build_macro_stress(fred)
    out = z_frame.merge(stress, on="quarter", how="left").sort_values("quarter")
    out["quarter"] = pd.to_datetime(out["quarter"])

    path = _macro_features_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, index=False)
    return out.reset_index(drop=True)


def _connect() -> duckdb.DuckDBPyConnection:
    """Open a connection with the cached parquet files registered as views."""
    if not _macro_features_path().exists():
        materialize_macro_features()
    if not _disclosure_features_path().exists():
        build_features()

    # Paths are internal, not user input. DuckDB cannot bind a parameter inside
    # read_parquet during CREATE VIEW, so the controlled path is inlined.
    macro_path = _macro_features_path().as_posix()
    disclosure_path = _disclosure_features_path().as_posix()
    con = duckdb.connect()
    con.execute(f"CREATE VIEW macro AS SELECT * FROM read_parquet('{macro_path}')")
    con.execute(
        f"CREATE VIEW disclosure AS SELECT * FROM read_parquet('{disclosure_path}')"
    )
    return con


def build_feature_table(force_refresh: bool = False) -> pd.DataFrame:
    """
    Join macro features with disclosure shares using SQL.

    The disclosure parquet is long (one row per theme and quarter), so the
    query pivots the core themes into one column each, then left joins to the
    macro features on quarter.
    """
    if force_refresh:
        materialize_macro_features()
        build_features(force_refresh=True)

    con = _connect()

    share_cases = ",\n            ".join(
        f"MAX(CASE WHEN theme = '{theme}' THEN share_pct END) AS {column}"
        for theme, column in config.CORE_THEME_SHARE_COLUMNS.items()
    )
    share_columns = ", ".join(config.CORE_THEME_SHARE_COLUMNS.values())

    query = f"""
        WITH wide_disclosure AS (
            SELECT
                quarter,
            {share_cases}
            FROM disclosure
            GROUP BY quarter
        )
        SELECT
            m.*,
            {share_columns}
        FROM macro m
        LEFT JOIN wide_disclosure w ON m.quarter = w.quarter
        ORDER BY m.quarter
    """
    out = con.execute(query).df()
    con.close()
    out["quarter"] = pd.to_datetime(out["quarter"])
    return out


def query_store(sql: str) -> pd.DataFrame:
    """
    Run arbitrary SQL against the cached data.

    Two views are available: macro (quarterly macro features and stress score)
    and disclosure (long theme, quarter, hits, denominator, share_pct).
    """
    con = _connect()
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def top_anxiety_changes() -> pd.DataFrame:
    """
    Per theme, the quarter over quarter change in disclosure share.

    Uses a SQL window function (LAG over quarter) rather than pandas. Feeds the
    top anxieties panel.
    """
    sql = """
        SELECT
            theme,
            quarter,
            share_pct AS share,
            share_pct - LAG(share_pct) OVER (
                PARTITION BY theme ORDER BY quarter
            ) AS qoq_change
        FROM disclosure
        ORDER BY theme, quarter
    """
    return query_store(sql)


if __name__ == "__main__":
    table = build_feature_table()
    print(f"Feature table: {table.shape[0]} quarters, {table.shape[1]} columns")
    print("Columns:", list(table.columns))
    print(table.tail(3).to_string(index=False))
    print("\nTop anxiety changes (last 5 rows):")
    print(top_anxiety_changes().dropna().tail(5).to_string(index=False))
