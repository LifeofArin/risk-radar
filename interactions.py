"""Session-state helpers for dashboard widgets (no Streamlit import)."""

from __future__ import annotations

import pandas as pd

import config


def resolve_episode_quarter(target: str, quarters: list[pd.Timestamp]) -> pd.Timestamp | None:
    ts = pd.Timestamp(target)
    if ts in quarters:
        return ts
    if not quarters:
        return None
    return min(quarters, key=lambda q: abs(q - ts))


def episode_label_for_quarter(
    as_of: pd.Timestamp,
    quarters: list[pd.Timestamp],
) -> str | None:
    """Shock pill label for a quarter, if it matches a configured episode."""
    target = pd.Timestamp(as_of)
    for episode in config.EPISODE_SNAPSHOTS:
        resolved = resolve_episode_quarter(episode["quarter"], quarters)
        if resolved is not None and pd.Timestamp(resolved) == target:
            return episode["label"]
    return None


def episode_quarter_for_label(
    label: str,
    quarters: list[pd.Timestamp],
) -> pd.Timestamp | None:
    for episode in config.EPISODE_SNAPSHOTS:
        if episode["label"] != label:
            continue
        return resolve_episode_quarter(episode["quarter"], quarters)
    return None


def sync_episode_pill_state(session: dict, quarters: list[pd.Timestamp]) -> None:
    """Align shock pill selection with the as-of quarter in session state."""
    current = session.get("as_of_quarter")
    if current is None:
        return
    label = episode_label_for_quarter(pd.Timestamp(current), quarters)
    if label:
        session["episode_jump_pills"] = label
    else:
        session.pop("episode_jump_pills", None)


def jump_from_pill_state(session: dict, quarters: list[pd.Timestamp]) -> None:
    """Move the as-of quarter when a shock pill is selected."""
    label = session.get("episode_jump_pills")
    if not label:
        return
    resolved = episode_quarter_for_label(str(label), quarters)
    if resolved is not None:
        session["as_of_quarter"] = resolved


def theme_widget_key(prefix: str, theme: str) -> str:
    """Stable widget key for theme strings with quotes and spaces."""
    safe = "".join(ch if ch.isalnum() else "_" for ch in theme)
    safe = safe.strip("_")[:40] or "theme"
    return f"{prefix}_{safe}"
