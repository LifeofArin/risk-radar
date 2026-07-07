"""Shared figure theming and annotations.

apply_theme pulls colors from config.COLORS so there is one source of truth.
Existing charts theme themselves through charts._layout. New figures added in
the experience layer call apply_theme. stress_color is re-exported from styles
so callers have one import for color helpers.
"""

from __future__ import annotations

import plotly.graph_objects as go

import config
from styles import stress_color  # re-exported, single definition lives in styles

__all__ = ["apply_theme", "add_crisis_annotations", "stress_color"]


def apply_theme(fig: go.Figure) -> go.Figure:
    """Apply the dashboard background, panel, and font colors to a figure."""
    c = config.COLORS
    fig.update_layout(
        paper_bgcolor=c["ink"],
        plot_bgcolor=c["panel"],
        font=dict(color=c["paper"], family=config.FONTS["body"]),
    )
    fig.update_xaxes(gridcolor=config.CHART_GRID, zerolinecolor=config.CHART_GRID)
    fig.update_yaxes(gridcolor=config.CHART_GRID, zerolinecolor=config.CHART_GRID)
    return fig


def add_crisis_annotations(
    fig: go.Figure,
    crisis_events: list[dict],
    y_ref: float = 0.97,
) -> None:
    """
    Add a dotted vertical line and a small label for each named event.

    Quarter strings parse to quarter end dates so they line up with the
    datetime x axis the charts use. The accent color is the existing macro
    blue from config, not a new token.
    """
    accent = config.COLORS["macro"]
    for event in crisis_events:
        when = config.quarter_label_to_timestamp(event["quarter"])
        fig.add_vline(
            x=when,
            line_width=1,
            line_dash="dot",
            line_color=accent,
            opacity=0.5,
        )
        fig.add_annotation(
            x=when,
            y=y_ref,
            yref="paper",
            text=event["label"],
            showarrow=False,
            textangle=-60,
            font=dict(size=9, color=config.COLORS["muted"], family=config.FONTS["body"]),
            xanchor="left",
        )
