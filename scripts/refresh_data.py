"""Pull fresh data and rebuild feature cache."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
from data_edgar import (
    hand_check_quarter,
    load_edgar_data,
    print_spot_checks,
    warn_if_shares_too_high,
)
from data_fred import load_fred_data
from features import build_features


def main() -> None:
    print("Refreshing FRED series...")
    load_fred_data(force_refresh=True)

    print("Refreshing EDGAR counts (form index denominator, cached hits where possible)...")
    edgar = load_edgar_data(force_refresh=False)
    print_spot_checks(edgar)
    warn_if_shares_too_high(edgar)
    hand_check_quarter(edgar, "Recession", "2024-12-31")

    print("Rebuilding features...")
    build_features(force_refresh=True)

    print("Done. Cached files are in", config.DATA_RAW_DIR)


if __name__ == "__main__":
    main()
