"""Plotly charts for the Risk Radar dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import config
from styles import hex_rgba, stress_color


def _series_line_color(hex_color: str, *, dimmed: bool = False) -> str:
    """Line color with optional dimming. Uses alpha on the stroke, not trace opacity."""
    return hex_rgba(hex_color, 0.22 if dimmed else 1.0)


def _layout(
    title: str | None = None,
    *,
    legend: str = "none",
    height: int | None = None,
    margin_bottom: int | None = None,
) -> dict:
    """Plotly layout tuned for Streamlit columns (no title/legend overlap)."""
    c = config.COLORS
    f = config.FONTS
    margin = dict(l=52, r=20, t=36, b=margin_bottom or 52)

    layout: dict = dict(
        paper_bgcolor=c["panel"],
        plot_bgcolor=c["panel"],
        font=dict(family=f["body"], color=c["paper"], size=11),
        margin=margin,
        hovermode="x unified",
        xaxis=dict(
            gridcolor=config.CHART_GRID,
            zerolinecolor=config.CHART_GRID,
            linecolor=config.CHART_GRID,
            automargin=True,
        ),
        yaxis=dict(
            gridcolor=config.CHART_GRID,
            zerolinecolor=config.CHART_GRID,
            linecolor=config.CHART_GRID,
            automargin=True,
        ),
    )

    if title:
        layout["title"] = dict(
            text=title,
            font=dict(family=f["heading"], color=c["paper"], size=13),
            x=0,
            xanchor="left",
            y=0.97,
            yanchor="top",
        )
        margin["t"] = 42
    else:
        margin["t"] = 20

    if legend == "none":
        layout["showlegend"] = False
    elif legend == "bottom":
        margin["b"] = margin_bottom or 96
        layout["legend"] = dict(
            orientation="h",
            tracegroupgap=6,
            yanchor="top",
            y=-0.34,
            xanchor="left",
            x=0,
            font=dict(size=9, color=c["paper"]),
            bgcolor="rgba(0,0,0,0)",
        )
    elif legend == "right":
        margin["r"] = 118
        layout["legend"] = dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="left",
            x=1.02,
            font=dict(size=9, color=c["paper"]),
            bgcolor="rgba(0,0,0,0)",
        )
    elif legend == "top-right":
        layout["legend"] = dict(
            orientation="v",
            yanchor="top",
            y=0.98,
            xanchor="right",
            x=0.99,
            font=dict(size=9, color=c["paper"]),
            bgcolor="rgba(0,0,0,0)",
        )

    if height is None:
        height = config.CHART_HEIGHT_MAIN
    layout["height"] = height
    layout["autosize"] = True
    layout["margin"] = margin
    return layout


def _recession_periods(fred: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Contiguous NBER recession spans from the cached USREC series."""
    series_id = config.NBER_RECESSION_SERIES
    frame = fred.loc[fred["series_id"] == series_id].copy()
    if frame.empty:
        return []

    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date")

    periods: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    start: pd.Timestamp | None = None
    prev: pd.Timestamp | None = None
    for _, row in frame.iterrows():
        current = pd.Timestamp(row["date"])
        if row["value"] >= 0.5:
            if start is None:
                start = current
            prev = current
        elif start is not None and prev is not None:
            periods.append((start, prev))
            start = None
            prev = None
    if start is not None and prev is not None:
        periods.append((start, prev))
    return periods


def _add_timeline_overlays(fig: go.Figure, fred: pd.DataFrame) -> None:
    """NBER recession bands and fixed shock markers."""
    shapes = list(fig.layout.shapes) if fig.layout.shapes else []
    annotations = list(fig.layout.annotations) if fig.layout.annotations else []

    recession_periods = _recession_periods(fred)
    for start, end in recession_periods:
        shapes.append(
            dict(
                type="rect",
                xref="x",
                yref="paper",
                x0=start,
                x1=end,
                y0=0,
                y1=1,
                fillcolor=config.RECESSION_BAND_COLOR,
                line=dict(width=0),
                layer="below",
            )
        )

    # Label the bands once so a reviewer knows they are ex-post, not a live input.
    if recession_periods:
        first_start = recession_periods[0][0]
        annotations.append(
            dict(
                x=first_start,
                xref="x",
                y=1,
                yref="paper",
                yanchor="bottom",
                text=config.RECESSION_BAND_LABEL,
                showarrow=False,
                font=dict(size=10, color=config.COLORS["muted"]),
                align="left",
            )
        )

    for shock in config.SHOCK_MARKERS:
        when = pd.Timestamp(shock["quarter"])
        shapes.append(
            dict(
                type="line",
                xref="x",
                yref="paper",
                x0=when,
                x1=when,
                y0=0,
                y1=1,
                line=dict(color=config.SHOCK_LINE_COLOR, width=1, dash="dot"),
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=when,
                y=-0.12,
                xref="x",
                yref="paper",
                text=shock["label"],
                showarrow=False,
                font=dict(size=9, color=config.COLORS["muted"]),
                xanchor="center",
                yanchor="top",
            )
        )

    fig.update_layout(shapes=shapes, annotations=annotations)


def _add_scrub_marker(fig: go.Figure, as_of: pd.Timestamp | None) -> None:
    """Vertical line and label for the dashboard as-of quarter."""
    if as_of is None:
        return
    as_of = pd.Timestamp(as_of)
    shapes = list(fig.layout.shapes) if fig.layout.shapes else []
    annotations = list(fig.layout.annotations) if fig.layout.annotations else []

    shapes.append(
        dict(
            type="line",
            xref="x",
            yref="paper",
            x0=as_of,
            x1=as_of,
            y0=0,
            y1=1,
            line=dict(color=config.COLORS["interactive"], width=2),
            layer="above",
        )
    )
    label = f"{as_of.year} Q{as_of.quarter}"
    annotations.append(
        dict(
            x=as_of,
            y=1.04,
            xref="x",
            yref="paper",
            text=label,
            showarrow=False,
            font=dict(size=10, color=config.COLORS["interactive"]),
            xanchor="center",
            yanchor="bottom",
        )
    )
    fig.update_layout(shapes=shapes, annotations=annotations)


def _share_hover_text(part: pd.DataFrame, label: str) -> list[str]:
    texts = []
    for _, row in part.iterrows():
        line = f"{label}: {float(row['share_pct']):.1f}%"
        if config.share_uses_document_count(row.get("hits_method")):
            line += f"<br>{config.DOCUMENT_COUNT_SHARE_NOTE}"
        texts.append(line)
    return texts


def disclosure_chart(
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
    focus_theme: str | None = None,
    x_range: tuple[pd.Timestamp, pd.Timestamp] | None = None,
    as_of: pd.Timestamp | None = None,
) -> go.Figure:
    focus_theme = config.resolve_theme_key(focus_theme)
    core_names = [theme["name"] for theme in config.CORE_THEMES]
    all_frame = disclosure.copy()
    all_frame["quarter"] = pd.to_datetime(all_frame["quarter"])
    frame = all_frame.loc[all_frame["theme"].isin(core_names)]
    focus_is_core = bool(focus_theme and config.is_core_theme(focus_theme))
    focus_is_watchlist = bool(focus_theme and config.is_watchlist_theme(focus_theme))
    focus_slug = config.theme_focus_slug(focus_theme)

    fig = go.Figure()

    for idx, theme in enumerate(core_names):
        part = frame.loc[frame["theme"] == theme].sort_values("quarter")
        color = config.disclosure_theme_color(theme, idx)
        if focus_is_core and theme != focus_theme:
            line_color = _series_line_color(color, dimmed=True)
            width = 1.5
        elif focus_is_core and theme == focus_theme:
            line_color = _series_line_color(color, dimmed=False)
            width = 3.0
        else:
            line_color = _series_line_color(color, dimmed=False)
            width = 2.0
        fig.add_trace(
            go.Scatter(
                x=part["quarter"],
                y=part["share_pct"],
                mode="lines",
                name=theme,
                visible=True,
                line=dict(color=line_color, width=width),
                opacity=1.0,
                text=_share_hover_text(part, theme),
                hovertemplate="%{text}<extra></extra>",
            )
        )

    if focus_is_watchlist:
        overlay = all_frame.loc[all_frame["theme"] == focus_theme].sort_values("quarter")
        if not overlay.empty:
            overlay_label = config.theme_display_name(focus_theme)
            overlay_color = config.watchlist_chart_color(focus_theme)
            fig.add_trace(
                go.Scatter(
                    x=overlay["quarter"],
                    y=overlay["share_pct"],
                    mode="lines",
                    name=overlay_label,
                    visible=True,
                    line=dict(color=overlay_color, width=2.0),
                    opacity=1.0,
                    text=_share_hover_text(overlay, overlay_label),
                    hovertemplate="%{text}<extra></extra>",
                )
            )

    if as_of is not None:
        as_of = pd.Timestamp(as_of)
        live_x: list[pd.Timestamp] = []
        live_y: list[float] = []
        live_text: list[str] = []
        live_colors: list[str] = []
        marker_themes: list[tuple[str, str | None]] = [
            (theme, config.disclosure_theme_color(theme, idx))
            for idx, theme in enumerate(core_names)
        ]
        if focus_is_watchlist:
            marker_themes.append((focus_theme, config.watchlist_chart_color(focus_theme)))
        for theme, color in marker_themes:
            if focus_is_core and theme != focus_theme:
                continue
            part = all_frame.loc[all_frame["theme"] == theme]
            row = part.loc[pd.to_datetime(part["quarter"]) == as_of]
            if row.empty:
                continue
            val = float(row.iloc[-1]["share_pct"])
            label = config.theme_display_name(theme)
            live_x.append(as_of)
            live_y.append(val)
            hover_line = f"{label}: {val:.1f}%"
            if config.share_uses_document_count(row.iloc[-1].get("hits_method")):
                hover_line += f"<br>{config.DOCUMENT_COUNT_SHARE_NOTE}"
            live_text.append(hover_line)
            live_colors.append(color)
        if live_x:
            fig.add_trace(
                go.Scatter(
                    x=live_x,
                    y=live_y,
                    mode="markers",
                    name="As-of readings",
                    marker=dict(
                        size=10,
                        color=live_colors,
                        line=dict(width=1.5, color=config.COLORS["paper"]),
                    ),
                    hovertext=live_text,
                    hoverinfo="text",
                    showlegend=False,
                )
            )
    layout = _layout(
        legend="bottom",
        margin_bottom=148 if focus_is_watchlist else 132,
    )
    fig.update_layout(**layout)
    fig.update_layout(
        uirevision=False,
        datarevision=focus_slug,
        legend=dict(
            orientation="h",
            traceorder="normal",
            yanchor="top",
            y=-0.46 if focus_is_watchlist else -0.42,
            xanchor="left",
            x=0,
            itemclick=False,
            itemdoubleclick=False,
        )
    )
    fig.update_yaxes(title="Share of filings (%)")
    if x_range is not None:
        fig.update_xaxes(range=[x_range[0], x_range[1]])
    _add_timeline_overlays(fig, fred)
    _add_scrub_marker(fig, as_of)
    return fig


def stress_chart(
    macro: pd.DataFrame,
    fred: pd.DataFrame,
    x_range: tuple[pd.Timestamp, pd.Timestamp] | None = None,
    as_of: pd.Timestamp | None = None,
) -> go.Figure:
    frame = macro.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    if as_of is not None:
        as_of = pd.Timestamp(as_of)
        sizes = [11 if pd.Timestamp(q) == as_of else 7 for q in frame["quarter"]]
    else:
        sizes = [7] * len(frame)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=frame["quarter"],
            y=frame["stress_score"],
            mode="lines",
            line=dict(color=config.CHART_STRESS_LINE, width=2.5),
            name="Stress",
            showlegend=False,
            fill="tozeroy",
            fillcolor=config.CHART_STRESS_FILL,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=frame["quarter"],
            y=frame["stress_score"],
            mode="markers",
            marker=dict(
                color=[stress_color(v) for v in frame["stress_score"]],
                size=sizes,
                line=dict(width=0),
            ),
            name="Reading",
            showlegend=False,
        )
    )
    fig.update_layout(**_layout(legend="none", margin_bottom=82))
    fig.update_yaxes(title="Score (0 to 100)", range=[0, 100])
    if x_range is not None:
        fig.update_xaxes(range=[x_range[0], x_range[1]])
    _add_timeline_overlays(fig, fred)
    _add_scrub_marker(fig, as_of)
    return fig


def crossover_lag_chart(corr_table: pd.DataFrame, best_lag: int | None) -> go.Figure:
    from viz import apply_theme

    colors = [
        config.INTERACTION_ACCENT
        if row["lag"] == best_lag
        else config.COLORS["chart_muted"]
        for _, row in corr_table.iterrows()
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=corr_table["lag"],
            y=corr_table["correlation"],
            marker_color=colors,
        )
    )
    fig.update_layout(**_layout(legend="none", margin_bottom=72))
    # Match the overlay chart height and theme so the two crossover panels are equal.
    fig.update_layout(height=300, transition={"duration": 400, "easing": "cubic-in-out"})
    fig.update_xaxes(automargin=True)
    fig.update_xaxes(title="Lag in quarters (positive = macro leads)")
    fig.update_yaxes(title="Correlation", range=[-1, 1])
    apply_theme(fig)
    return fig


def _norm_series(series: pd.Series) -> pd.Series:
    lo = series.min()
    hi = series.max()
    if hi <= lo:
        return pd.Series(0.5, index=series.index)
    return (series - lo) / (hi - lo)


def crossover_lag_slider_chart(
    paired: pd.DataFrame,
    corr_by_lag: pd.DataFrame,
    theme_name: str,
    best_lag: int | None,
) -> go.Figure:
    """Plotly slider chart that shifts macro against disclosure by lag, client side."""
    merged = paired.copy()
    merged["quarter"] = pd.to_datetime(merged["quarter"])
    merged = merged.sort_values("quarter").reset_index(drop=True)

    lags = list(range(config.LEADLAG_MIN_LAG, config.LEADLAG_MAX_LAG + 1))
    default_lag = best_lag if best_lag is not None else 0
    if default_lag not in lags:
        default_lag = 0

    fig = go.Figure()
    for lag in lags:
        shifted = merged["macro_value"].shift(lag)
        valid = merged["share_pct"].notna() & shifted.notna()
        plot_frame = merged.loc[valid].copy()
        plot_frame["macro_shifted"] = shifted.loc[valid]
        visible = lag == default_lag
        fig.add_trace(
            go.Scatter(
                x=plot_frame["quarter"],
                y=_norm_series(plot_frame["share_pct"]),
                mode="lines",
                name=f"{theme_name} share (norm)",
                line=dict(color=config.CHART_DISCLOSURE_LINE, width=2),
                visible=visible,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=plot_frame["quarter"],
                y=_norm_series(plot_frame["macro_shifted"]),
                mode="lines",
                name="Macro pair (norm)",
                line=dict(color=config.CHART_MACRO_LINE, width=2, dash="dot"),
                visible=visible,
            )
        )

    steps = []
    for i, lag in enumerate(lags):
        visible = [False] * (len(lags) * 2)
        visible[i * 2] = True
        visible[i * 2 + 1] = True
        steps.append(
            dict(
                method="update",
                args=[
                    {"visible": visible},
                    {},
                ],
                label=str(lag),
            )
        )

    layout = _layout(
        legend="bottom",
        height=config.CHART_HEIGHT_CROSSOVER,
        margin_bottom=108,
    )
    layout["sliders"] = [
        dict(
            active=lags.index(default_lag),
            currentvalue={"prefix": "Lag: ", "suffix": " Q"},
            pad=dict(t=36, b=12),
            steps=steps,
        )
    ]
    layout["margin"]["b"] = 118
    fig.update_layout(**layout)
    fig.update_yaxes(title="Normalized level (0 to 1 within each series)")
    return fig


def crossover_overlay_chart(paired: pd.DataFrame, theme_name: str) -> go.Figure:
    """Normalized overlay so both series share one axis."""
    merged = paired.copy()
    merged["quarter"] = pd.to_datetime(merged["quarter"])
    merged = merged.sort_values("quarter")
    if merged.empty:
        fig = go.Figure()
        fig.update_layout(**_layout("Aligned series"))
        return fig

    merged["disc_norm"] = _norm_series(merged["share_pct"])
    merged["macro_norm"] = _norm_series(merged["macro_value"])

    fig = make_subplots(specs=[[{"secondary_y": False}]])
    fig.add_trace(
        go.Scatter(
            x=merged["quarter"],
            y=merged["disc_norm"],
            mode="lines",
            name=f"{theme_name} share (norm)",
            line=dict(color=config.CHART_DISCLOSURE_LINE, width=2),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=merged["quarter"],
            y=merged["macro_norm"],
            mode="lines",
            name="Macro pair (norm)",
            line=dict(color=config.CHART_MACRO_LINE, width=2, dash="dot"),
        )
    )
    fig.update_layout(**_layout(legend="top-right"))
    fig.update_yaxes(title="Normalized level (0 to 1 within each series)")
    return fig


def validation_bucket_chart(study: dict) -> go.Figure:
    """Bar chart of mean forward outcome by gap bucket with baseline reference."""
    bucket_order = list(config.VALIDATION_BUCKET_LABELS.keys())
    labels = [config.VALIDATION_BUCKET_LABELS[b] for b in bucket_order]
    means = []
    counts = []
    for bucket_id in bucket_order:
        bucket = study["buckets"][bucket_id]
        means.append(bucket["mean_forward"] if bucket["mean_forward"] is not None else 0.0)
        counts.append(bucket["n"])

    colors = [
        config.COLORS["alarm"],
        config.COLORS["disclosure"],
        config.COLORS["chart_muted"],
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=labels,
            y=means,
            marker_color=colors,
            text=[f"n={n}" for n in counts],
            textposition="outside",
            hovertemplate="%{x}<br>Mean: %{y:.3f}<extra></extra>",
        )
    )
    baseline = study.get("baseline_mean")
    if baseline is not None:
        fig.add_hline(
            y=baseline,
            line=dict(color=config.COLORS["interactive"], width=1.5, dash="dash"),
            annotation_text="All quarters",
            annotation_position="top right",
            annotation_font=dict(size=10, color=config.COLORS["muted"]),
        )

    title = (
        f"{study['forward_label']} ({study['unit']}) after gap bucket"
    )
    fig.update_layout(**_layout(title, legend="none", margin_bottom=88))
    fig.update_xaxes(tickangle=-18, automargin=True)
    fig.update_yaxes(title=f"Mean change ({study['unit']})")
    return fig


def sparkline_svg(
    values: list[float],
    color: str | None = None,
    animate: bool = True,
    *,
    mark_last: bool = True,
) -> str:
    """Tiny inline SVG for watchlist share history."""
    if not values:
        return ""
    stroke = color or config.COLORS["muted"]
    width, height = 80, 24
    lo = min(values)
    hi = max(values)
    if hi <= lo:
        ys = [height / 2] * len(values)
    else:
        ys = [height - 2 - (v - lo) / (hi - lo) * (height - 4) for v in values]
    step = width / max(len(values) - 1, 1)
    points = " ".join(f"{i * step:.1f},{y:.1f}" for i, y in enumerate(ys))
    line_class = "sparkline-line sparkline-animate" if animate else "sparkline-line"
    last_x = (len(values) - 1) * step
    last_y = ys[-1]
    dot = (
        f'<circle class="sparkline-live-dot" cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.4" '
        f'fill="{stroke}" stroke="{config.COLORS["paper"]}" stroke-width="0.75" />'
        if mark_last
        else ""
    )
    return (
        f'<svg class="sparkline" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" aria-hidden="true">'
        f'<polyline class="{line_class}" fill="none" stroke="{stroke}" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round" points="{points}" />{dot}</svg>'
    )


def model_coefficient_chart(coefs: dict) -> go.Figure:
    """Horizontal bar of the top five features by absolute model weight."""
    items = sorted(coefs.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    items = list(reversed(items))
    names = [name for name, _ in items]
    values = [value for _, value in items]
    colors = [
        config.COLORS["alarm"] if value > 0 else config.COLORS["macro"]
        for value in values
    ]
    fig = go.Figure(go.Bar(x=values, y=names, orientation="h", marker_color=colors))
    fig.update_layout(
        height=240,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=config.COLORS["paper"], family=config.FONTS["mono"], size=12),
        xaxis=dict(
            title="coefficient",
            gridcolor=config.CHART_GRID,
            zerolinecolor=config.CHART_GRID,
        ),
        yaxis=dict(automargin=True),
        showlegend=False,
    )
    return fig


def render_model_comparison(macro_auc: float, combined_auc: float) -> go.Figure:
    """Horizontal bars comparing macro only vs macro plus disclosure AUC."""
    from viz import apply_theme

    c = config.COLORS
    delta = combined_auc - macro_auc
    bar_color = c["calm"] if delta > 0.02 else (c["warn"] if delta > 0 else c["muted"])

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[macro_auc], y=["Macro only"], orientation="h",
        marker_color=c["muted"], text=[f"{macro_auc:.3f}"], textposition="outside",
        textfont=dict(family=config.FONTS["mono"], size=13, color=c["paper"]),
    ))
    fig.add_trace(go.Bar(
        x=[combined_auc], y=["Macro + disclosure"], orientation="h",
        marker_color=bar_color, text=[f"{combined_auc:.3f}"], textposition="outside",
        textfont=dict(family=config.FONTS["mono"], size=13, color=c["paper"]),
    ))
    fig.update_layout(
        xaxis=dict(range=[0, 1], title="AUC-ROC"),
        showlegend=False, height=150, margin=dict(l=10, r=60, t=10, b=10), bargap=0.35,
        transition={"duration": 400, "easing": "cubic-in-out"},
    )
    # Put macro only on top so the higher result reads first.
    fig.update_yaxes(
        categoryorder="array", categoryarray=["Macro + disclosure", "Macro only"]
    )
    apply_theme(fig)
    return fig


def render_coefficients(coefs: dict, label_map: dict) -> go.Figure:
    """Top five feature coefficients by absolute magnitude, plain English labels."""
    from viz import apply_theme

    c = config.COLORS
    top5 = sorted(coefs.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    labels = [label_map.get(name, name) for name, _ in top5]
    values = [value for _, value in top5]
    colors = [c["alarm"] if value > 0 else c["calm"] for value in values]

    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker_color=colors,
        text=[f"{value:+.2f}" for value in values], textposition="outside",
        textfont=dict(family=config.FONTS["mono"], size=11, color=c["paper"]),
    ))
    fig.update_layout(
        height=230, margin=dict(l=10, r=60, t=10, b=10),
        xaxis_title="Coefficient (last fold)",
        transition={"duration": 400, "easing": "cubic-in-out"},
    )
    apply_theme(fig)
    return fig


def render_lag_overlay(series_a, series_b, lag, theme, macro_name) -> go.Figure:
    """
    Overlay the quarter over quarter changes of the two series, with the macro
    series shifted by the best lag. Differences, not levels, so the visual
    matches what the correlation is computed on. Crisis events are marked.
    """
    from viz import add_crisis_annotations, apply_theme

    b_shifted = series_b.shift(lag) if lag else series_b
    a_diff = series_a.diff().dropna()
    b_diff = b_shifted.diff().dropna()
    a_diff, b_diff = a_diff.align(b_diff, join="inner")

    c = config.COLORS
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=a_diff.index, y=a_diff.values, name=f"{theme} (changes)",
        line=dict(color=c["disclosure"], width=1.5),
    ))
    shift_name = f"{macro_name} shifted {lag}q" if lag else macro_name
    fig.add_trace(go.Scatter(
        x=b_diff.index, y=b_diff.values, name=f"{shift_name} (changes)",
        line=dict(color=c["calm"], width=1.5),
    ))
    fig.update_layout(
        height=300, margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(orientation="h", y=-0.2),
    )
    apply_theme(fig)
    # Major events only. The full list overlaps badly on this short chart.
    add_crisis_annotations(fig, config.CRISIS_EVENTS_MAJOR)
    return fig
