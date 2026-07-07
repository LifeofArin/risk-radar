"""Small display helpers for the Risk Radar app."""

from __future__ import annotations

import pandas as pd


def fmt_number(value, series_id: str = "") -> str:
    """
    Format a number for display. No scientific notation ever.

    Jobless claims (ICSA) and any large value format with commas. Small values
    (spreads under 10) get two decimals. Everything else gets one decimal.
    """
    if value is None or (hasattr(value, "__float__") and pd.isna(float(value))):
        return "n/a"
    v = float(value)
    sid = series_id.upper()
    if "ICSA" in sid or abs(v) > 10000:
        return f"{int(v):,}"
    if abs(v) < 10:
        return f"{v:.2f}"
    return f"{v:.1f}"


def quarter_label(dt) -> str:
    """Convert a quarter-end date to display form, for example 2017 Q2."""
    ts = pd.Timestamp(dt)
    return f"{ts.year} Q{ts.quarter}"
