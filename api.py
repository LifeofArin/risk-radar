"""Scoring API handler for Risk Radar.

This is the function the Zerve API block wraps. It takes a JSON payload and
returns the current stress reading, the modeled next quarter direction
probability, the regime label, and the top model factor. On Zerve, point the
deployed endpoint at handler. Locally, run the demo below.
"""

from __future__ import annotations

from model import score


def handler(payload: dict | None = None) -> dict:
    """
    Score conditions from a JSON payload.

    Payload may override any model feature (four macro z scores: t10y3m_z,
    baa10y_z, icsa_z, cpiaucsl_z, and six disclosure shares: recession_share,
    inflation_share, tariff_share, supply_chain_share, ai_share, cyber_share).
    Omitted fields default to the latest quarter, so an empty payload returns
    the current reading.
    """
    return score(payload or {})


if __name__ == "__main__":
    import json

    print("Current reading (empty payload):")
    print(json.dumps(handler({}), indent=2))
