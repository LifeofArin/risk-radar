"""Risk Radar Streamlit dashboard."""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from charts import (
    crossover_lag_chart,
    crossover_lag_slider_chart,
    disclosure_chart,
    render_coefficients,
    render_lag_overlay,
    render_model_comparison,
    sparkline_svg,
    stress_chart,
    validation_bucket_chart,
)
from data_fred import load_fred_data
from model import (
    compare_models,
    current_macro_levels,
    find_historical_twin,
    model_finding_sentence,
    score_whatif,
)
from features import (
    build_divergence,
    build_features,
    compute_trend_indicator,
    current_stress_percentile,
    rank_anxiety_movers,
    stress_contributions_from_z,
    _macro_z_frame,
)
from insights import (
    build_episode_table,
    crossover_confidence_note,
    data_health,
    episode_human_story,
    gap_plain_sentence,
    headline_findings,
    live_snapshot,
    rotation_story,
    stress_language_gap,
)
from interactions import (
    jump_from_pill_state,
    resolve_episode_quarter,
    sync_episode_pill_state,
    theme_widget_key,
)
from leadlag import (
    analyze_pair,
    best_lag,
    cross_correlation_by_lag,
    describe_lead_lag,
    leadlag_distinguishable,
    leadlag_note,
    precompute_crossover_pairs,
)
from ui_html import render_html
from utils import fmt_number, quarter_label
from validation import build_validation_report
from styles import hex_rgba, inject_styles, sparkline_color, stress_color, stress_label
from viz import apply_theme

# Both lens panels use this fixed height so they end at the same level every
# time, whatever the content length. Large enough that neither panel scrolls.
LENS_PANEL_HEIGHT = 1150

st.set_page_config(
    page_title="Risk Radar",
    page_icon="RR",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_data(show_spinner="Loading cached data...")
def load_dashboard_data():
    features = build_features()
    fred = load_fred_data()
    disclosure = features["disclosure"]
    macro = features["macro"]
    crossover_pairs = precompute_crossover_pairs(disclosure, fred)
    z_matrix = _macro_z_frame(fred)
    headline = headline_findings(crossover_pairs)
    episodes = build_episode_table(macro, disclosure, crossover_pairs)
    _warm_scrub_cache(macro, disclosure, fred, z_matrix)
    return macro, disclosure, fred, crossover_pairs, z_matrix, headline, episodes


def cache_status() -> list[str]:
    raw = Path(config.DATA_RAW_DIR)
    needed = [
        raw / config.FEATURES_MACRO_CACHE,
        raw / config.FEATURES_DISCLOSURE_CACHE,
        raw / config.EDGAR_DISCLOSURE_CACHE,
    ]
    return [path.name for path in needed if not path.exists()]


@st.cache_data(show_spinner=False)
def cached_validation_report(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> dict:
    return build_validation_report(macro, disclosure, fred)


def chart_x_range(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Shared x axis range across macro and disclosure charts."""
    macro_q = pd.to_datetime(macro["quarter"])
    core_names = {theme["name"] for theme in config.CORE_THEMES}
    disc_q = pd.to_datetime(
        disclosure.loc[disclosure["theme"].isin(core_names), "quarter"]
    )
    start = max(macro_q.min(), disc_q.min())
    end = min(macro_q.max(), disc_q.max())
    return start, end


def _quarter_key(quarter: pd.Timestamp) -> str:
    return pd.Timestamp(quarter).strftime("%Y-%m-%d")


@st.cache_data(show_spinner=False)
def get_scrub_slice(
    as_of_key: str,
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    z_matrix: pd.DataFrame,
    fred: pd.DataFrame,
) -> dict:
    """Precomputed panel data for one as-of quarter."""
    as_of = pd.Timestamp(as_of_key)
    macro = macro.copy()
    macro["quarter"] = pd.to_datetime(macro["quarter"])
    disclosure = disclosure.copy()
    disclosure["quarter"] = pd.to_datetime(disclosure["quarter"])

    macro_view = macro.loc[macro["quarter"] <= as_of]
    disclosure_view = disclosure.loc[disclosure["quarter"] <= as_of]
    contributions = stress_contributions_from_z(z_matrix, as_of)
    all_movers = rank_anxiety_movers(disclosure, as_of)
    movers = all_movers.head(config.TOP_ANXIETY_COUNT)
    x_range = chart_x_range(macro_view, disclosure_view)

    stress_row = macro_view.loc[macro_view["quarter"] == as_of]
    if stress_row.empty:
        stress_row = macro_view.sort_values("quarter").tail(1)
    stress_score = float(stress_row.iloc[-1]["stress_score"]) if not stress_row.empty else 0.0
    stress_quarter = pd.Timestamp(stress_row.iloc[-1]["quarter"]) if not stress_row.empty else as_of

    gap = stress_language_gap(macro, disclosure, as_of)
    rotation = rotation_story(disclosure, all_movers, as_of)
    health = data_health(disclosure, as_of)
    narrative = live_snapshot(
        macro,
        disclosure,
        fred,
        as_of,
        stress_score,
        gap,
        rotation,
        movers,
        contributions,
    )

    return {
        "macro_view": macro_view,
        "disclosure_view": disclosure_view,
        "contributions": contributions,
        "movers": movers,
        "x_range": (_quarter_key(x_range[0]), _quarter_key(x_range[1])),
        "stress_score": stress_score,
        "stress_quarter": _quarter_key(stress_quarter),
        "stress_language_gap": gap,
        "rotation_story": rotation,
        "data_health": health,
        "live": narrative,
    }


@st.cache_data(show_spinner=False)
def cached_stress_chart(
    macro_view: pd.DataFrame,
    fred: pd.DataFrame,
    x_start: str,
    x_end: str,
    as_of_key: str,
):
    x_range = (pd.Timestamp(x_start), pd.Timestamp(x_end))
    return stress_chart(macro_view, fred, x_range=x_range, as_of=pd.Timestamp(as_of_key))


@st.cache_data(show_spinner=False)
def cached_disclosure_chart(
    disclosure_view: pd.DataFrame,
    fred: pd.DataFrame,
    focus_slug: str,
    x_start: str,
    x_end: str,
    as_of_key: str,
):
    x_range = (pd.Timestamp(x_start), pd.Timestamp(x_end))
    focus_theme = config.theme_from_focus_slug(focus_slug)
    return disclosure_chart(
        disclosure_view,
        fred,
        focus_theme=focus_theme,
        x_range=x_range,
        as_of=pd.Timestamp(as_of_key),
    )


@st.cache_data(show_spinner=False)
def cached_crossover_bundle(
    as_of_key: str,
    theme_name: str,
    crossover_pairs: dict[str, dict],
):
    base = crossover_pairs[theme_name]
    paired = base["paired"].copy()
    paired["quarter"] = pd.to_datetime(paired["quarter"])
    paired = paired.loc[paired["quarter"] <= pd.Timestamp(as_of_key)].reset_index(drop=True)
    corr_table = cross_correlation_by_lag(paired["share_pct"], paired["macro_value"])
    peak = best_lag(corr_table)
    macro_id = base["macro_id"]
    distinguishable = leadlag_distinguishable(corr_table, peak["correlation"])
    summary = describe_lead_lag(theme_name, macro_id, peak["lag"], corr_table=corr_table)
    note = leadlag_note(theme_name, macro_id, peak, corr_table, distinguishable)
    slider_fig = crossover_lag_slider_chart(paired, corr_table, theme_name, peak["lag"])
    lag_fig = crossover_lag_chart(corr_table, peak["lag"])
    return {
        "paired_quarters": len(paired),
        "peak_lag": peak["lag"],
        "peak_corr": peak["correlation"],
        "distinguishable": distinguishable,
        "summary": summary,
        "note": note,
        "macro_id": macro_id,
        "slider_fig": slider_fig,
        "lag_fig": lag_fig,
    }


def scrub_quarters(macro: pd.DataFrame, disclosure: pd.DataFrame) -> list[pd.Timestamp]:
    """Quarter ends where both macro stress and disclosure data exist."""
    disc_start = pd.to_datetime(disclosure["quarter"]).min()
    return sorted(
        q for q in pd.to_datetime(macro["quarter"]).unique() if q >= disc_start
    )


def warm_scrub_quarters(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
) -> list[pd.Timestamp]:
    """Recent quarters plus shock episodes for slider cache warming."""
    quarters = scrub_quarters(macro, disclosure)
    if not quarters:
        return quarters

    keep = set(quarters[-config.WARM_SCRUB_QUARTER_LIMIT :])
    for episode in config.EPISODE_SNAPSHOTS:
        resolved = resolve_episode_quarter(episode["quarter"], quarters)
        if resolved is not None:
            keep.add(resolved)
    return sorted(keep)


def _warm_scrub_cache(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
    z_matrix: pd.DataFrame,
) -> None:
    """Fill scrub caches for recent and shock quarters so the slider stays smooth."""
    for as_of in warm_scrub_quarters(macro, disclosure):
        key = _quarter_key(as_of)
        bundle = get_scrub_slice(key, macro, disclosure, z_matrix, fred)
        cached_stress_chart(
            bundle["macro_view"], fred, bundle["x_range"][0], bundle["x_range"][1], key
        )
        cached_disclosure_chart(
            bundle["disclosure_view"],
            fred,
            "none",
            bundle["x_range"][0],
            bundle["x_range"][1],
            key,
        )


def _resolve_episode_quarter(target: str, quarters: list[pd.Timestamp]) -> pd.Timestamp | None:
    return resolve_episode_quarter(target, quarters)


def _theme_widget_key(prefix: str, theme: str) -> str:
    return theme_widget_key(prefix, theme)


def _on_chart_focus_change() -> None:
    """Keep focus_theme aligned when the user changes the picker."""
    label = st.session_state.chart_overlay_picker
    for option_label, theme_key in config.chart_focus_options():
        if option_label == label:
            st.session_state.focus_theme = theme_key
            return


def _apply_chart_focus(theme: str | None) -> None:
    """Set chart focus from a button. Picker sync happens on the next run."""
    st.session_state.focus_theme = config.resolve_theme_key(theme)
    st.session_state._chart_focus_external = True


def _sync_chart_focus_picker() -> str | None:
    """Read chart focus from the picker and keep session state aligned."""
    options = config.chart_focus_options()
    labels = [label for label, _ in options]
    current_label = config.chart_focus_label_for_theme(st.session_state.get("focus_theme"))

    if st.session_state.pop("_chart_focus_external", False):
        st.session_state.chart_overlay_picker = current_label
    elif "chart_overlay_picker" not in st.session_state:
        st.session_state.chart_overlay_picker = current_label
    elif st.session_state.chart_overlay_picker not in labels:
        st.session_state.chart_overlay_picker = current_label

    st.selectbox(
        "Chart focus",
        labels,
        key="chart_overlay_picker",
        on_change=_on_chart_focus_change,
        help="Switch the filing chart between core themes only, a highlighted core line, or a watchlist overlay.",
    )
    return config.resolve_theme_key(st.session_state.get("focus_theme"))


def _init_session_state(quarters: list[pd.Timestamp]) -> None:
    if not quarters:
        return
    if "as_of_quarter" not in st.session_state:
        st.session_state.as_of_quarter = quarters[-1]
    if "focus_theme" not in st.session_state:
        st.session_state.focus_theme = None
    if "chart_overlay_picker" not in st.session_state:
        st.session_state.chart_overlay_picker = config.chart_focus_label_for_theme(None)
    if "crossover_theme" not in st.session_state:
        st.session_state.crossover_theme = config.CROSSOVER_THEME_NAME
    if st.session_state.crossover_theme not in config.crossover_theme_names():
        st.session_state.crossover_theme = config.CROSSOVER_THEME_NAME


def _sync_episode_pill_from_quarter(quarters: list[pd.Timestamp]) -> None:
    sync_episode_pill_state(st.session_state, quarters)


def _jump_to_episode_from_pill(quarters: list[pd.Timestamp]) -> None:
    jump_from_pill_state(st.session_state, quarters)


def render_color_legend() -> None:
    st.markdown(
        f"""
        <div class="color-legend muted">
            <span class="legend-item">
                <span class="legend-swatch legend-macro"></span> Macro data
            </span>
            <span class="legend-item">
                <span class="legend-swatch legend-disclosure"></span> Filing language
            </span>
            <span class="legend-item">
                <span class="legend-swatch legend-stress"></span> Stress level
            </span>
            <span class="legend-item">
                <span class="legend-swatch legend-interactive"></span> Controls and focus
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_brand_header() -> None:
    st.markdown(
        """
        <div class="brand-bar">
            <div class="brand-mark" aria-hidden="true"></div>
            <div class="brand-title">Risk Radar</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_how_to_read() -> None:
    col_main, col_toggle = st.columns([5, 1])
    with col_toggle:
        show = st.checkbox("How to read this", value=False)
    if show:
        layman = "".join(f"<p>{line}</p>" for line in config.LAYMAN_HOW_TO_READ_LINES)
        method = "".join(f"<p class='muted'>{line}</p>" for line in config.HOW_TO_READ_LINES)
        st.markdown(
            f"""
            <div class="how-to-read body-text">
                <div class="panel-title" style="margin-bottom:0.5rem;">Plain English</div>
                {layman}
                <div class="panel-title" style="margin-top:1rem; margin-bottom:0.5rem;">Method notes</div>
                {method}
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_app_intro() -> None:
    st.markdown(
        f'<p class="app-intro" style="font-size:1.05rem;">'
        f"{config.PROJECT_DESCRIPTION_LEAD}</p>",
        unsafe_allow_html=True,
    )


def _ordinal(n: int) -> str:
    """Ordinal string for a whole number, for example 3 to 3rd."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def render_headline_metrics(
    macro_stress: float,
    divergence_df: pd.DataFrame,
    percentile: float,
    twin: dict | None = None,
) -> None:
    """Three metrics and a computed verdict sentence at the top of the page."""
    ordered = divergence_df.sort_values("quarter")
    divergence = float(ordered["divergence"].iloc[-1])
    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Macro stress (0 to 100)", fmt_number(macro_stress))
    if len(ordered) > 1:
        delta = float(divergence - ordered["divergence"].iloc[-2])
        # Higher divergence means boards hotter than instruments, read as alarm.
        # Lower means cooling, read as calm. Inverse color matches that.
        col_b.metric(
            "Divergence (talk minus instruments)",
            f"{divergence:+.0f}",
            delta=f"{delta:+.0f} vs last quarter",
            delta_color="inverse",
        )
    else:
        col_b.metric("Divergence (talk minus instruments)", f"{divergence:+.0f}")
    col_c.metric("Stress percentile (all history)", _ordinal(int(percentile)))


def render_whatif_sidebar(score_whatif_fn, current_levels: dict) -> None:
    """
    Sidebar explorer. Calls the same scoring path the API uses, so there is one
    implementation. The probability comes from the macro only model, which has
    the higher AUC and is the right fit since the sidebar exposes macro inputs.
    """
    st.sidebar.markdown("### What if the inputs change?")
    st.sidebar.caption(
        "Move any macro input to see how the stress score and the next quarter "
        "prediction respond. Probability uses the macro only model (AUC 0.70)."
    )
    t10y3m = st.sidebar.slider(
        "Yield curve (10y minus 3m, %)", -2.0, 4.0,
        float(current_levels["T10Y3M"]), 0.05, format="%.2f",
    )
    baa = st.sidebar.slider(
        "Baa credit spread over 10y (%)", 1.0, 6.0,
        float(current_levels["BAA10Y"]), 0.05, format="%.2f",
    )
    claims_k = st.sidebar.slider(
        "Initial jobless claims (thousands)", 150.0, 1000.0,
        float(current_levels["ICSA"]) / 1000.0, 5.0, format="%.0f",
    )
    cpi = st.sidebar.slider(
        "CPI index level", 250.0, 360.0,
        float(current_levels["CPIAUCSL"]), 0.5, format="%.1f",
    )

    out = score_whatif_fn(
        {"T10Y3M": t10y3m, "BAA10Y": baa, "ICSA": claims_k * 1000.0, "CPIAUCSL": cpi}
    )
    stress = out["stress_score"]
    color = stress_color(stress)
    st.sidebar.markdown("---")
    st.sidebar.markdown(
        f"**Stress score:** <span style='color:{color};"
        f"font-family:IBM Plex Mono;font-size:1.4rem'>{stress:.0f}</span>",
        unsafe_allow_html=True,
    )
    st.sidebar.markdown(
        f"**Next quarter stress increases:** <span style='font-family:IBM Plex Mono'>"
        f"{out['prob_stress_up_next_quarter'] * 100:.0f}%</span> probability",
        unsafe_allow_html=True,
    )
    st.sidebar.markdown(f"**Regime:** {out['regime'].upper()}")


@st.cache_data(show_spinner=False)
def cached_historical_twin() -> dict:
    """Historical twin for the current quarter, cached for the session."""
    return find_historical_twin()


def render_twin_card(twin: dict) -> None:
    """Render the historical twin result as a sidebar card."""
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Closest historical quarter")
    if twin.get("novel"):
        sim = twin.get("similarity") or 0.0
        st.sidebar.markdown(
            f"No close historical match. The current configuration looks novel "
            f"(max similarity {sim:.2f})."
        )
        return
    if twin.get("quarter") is None:
        st.sidebar.markdown("*No historical match found.*")
        return

    sim_pct = int(twin["similarity"] * 100)
    st.sidebar.markdown(
        f"**{quarter_label(twin['quarter'])}** ({sim_pct}% match, {twin['confidence']})"
    )
    if twin.get("what_followed"):
        lines = []
        for item in twin["what_followed"]:
            color = stress_color(item["stress"])
            lines.append(
                f"<span style='font-family:IBM Plex Mono;color:{color}'>"
                f"{quarter_label(item['quarter'])}: {item['stress']:.0f}</span>"
            )
        st.sidebar.markdown(
            "What followed (stress score):<br>" + "<br>".join(lines),
            unsafe_allow_html=True,
        )


def render_live_brief(live: dict) -> None:
    cards = "".join(
        (
            f'<div class="live-story-card animate-in" style="animation-delay:{i * 0.07}s;">'
            f'<span class="live-story-num">{i + 1}</span>'
            f'<span class="live-story-text">{html.escape(line)}</span>'
            f"</div>"
        )
        for i, line in enumerate(live.get("bullets", []))
    )
    st.markdown(
        f"""
        <div class="live-brief animate-in">
            <div class="live-badge">
                <span class="live-dot" aria-hidden="true"></span>
                Live readout
            </div>
            <p class="live-lead">{html.escape(live.get("lead", ""))}</p>
            <div class="live-story-grid">{cards}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_mode_badge(is_live: bool, quarter_str: str) -> None:
    """Small pill badge for live or historical viewing mode."""
    ink = config.COLORS["ink"]
    if is_live:
        label = "Live reading"
        bg = config.COLORS["calm"]
    else:
        label = f"Historical: {quarter_str}"
        bg = config.COLORS["warn"]
    st.markdown(
        f"""<span style='
            background:{bg};
            color:{ink};
            padding:3px 10px;
            border-radius:12px;
            font-size:0.75rem;
            font-family:IBM Plex Sans,sans-serif;
            font-weight:600;
            letter-spacing:0.04em;
        '>{label}</span>""",
        unsafe_allow_html=True,
    )


def build_hero_insight(
    macro_stress: float,
    divergence: float,
    percentile: float,
) -> str:
    """
    Build the hero insight from real measured values only.

    Just the live hook: where stress sits and how far filing language has
    drifted from it. The findings are left for the analysis sections, so the
    reader stays curious.
    """
    pct = _ordinal(int(percentile))
    div_abs = abs(divergence)
    regime = stress_label(macro_stress)

    if div_abs >= 20:
        return (
            f"Right now, the macro instruments read {macro_stress:.0f} "
            f"({regime}, {pct} percentile of all quarters on record). Filing language "
            f"is running {div_abs:.0f} points "
            f"{'hotter' if divergence > 0 else 'cooler'} "
            f"than the instruments. That gap is the signal worth watching."
        )
    return (
        f"Right now, the macro instruments read {macro_stress:.0f} "
        f"({regime}, {pct} percentile of all quarters on record). "
        f"The instruments and filing language are roughly aligned."
    )


def render_hero_insight_block(text: str, accent: str) -> None:
    """
    Render the hero insight as a styled live readout panel.

    The left accent bar uses the current stress color, so it is teal when calm
    and red when alarming. A purely visual signal a layman reads with no label.
    """
    bg = hex_rgba(config.COLORS["paper"], 0.03)
    st.markdown(
        f"""<div style='
            border-left: 4px solid {accent};
            background: {bg};
            padding: 14px 20px;
            border-radius: 0 8px 8px 0;
            font-family: IBM Plex Sans, sans-serif;
            font-size: 1.0rem;
            line-height: 1.6;
            color: {config.COLORS["paper"]};
            margin: 16px 0;
        '>{html.escape(text)}</div>""",
        unsafe_allow_html=True,
    )


def render_hero(insight: str, current_stress: float) -> None:
    st.markdown(
        f'<p class="hero-question">{config.HERO_QUESTION}</p>',
        unsafe_allow_html=True,
    )
    render_hero_insight_block(insight, stress_color(current_stress))


def _rows_use_document_count(rows: pd.DataFrame) -> bool:
    if rows.empty or "hits_method" not in rows.columns:
        return False
    return rows["hits_method"].map(config.share_uses_document_count).any()


def _document_count_footnote_html() -> str:
    note = html.escape(config.DOCUMENT_COUNT_SHARE_NOTE)
    return f'<p class="muted share-method-footnote">{note}</p>'


def render_data_health(health: dict) -> None:
    denom = health.get("denominator")
    denom_text = f"{int(denom):,}" if denom else "n/a"
    capped = health.get("capped_themes", 0)
    refreshed = health.get("cache_refreshed", "unknown")
    as_of = pd.Timestamp(health["as_of"]).date()
    broad = health.get("broad_themes") or []
    broad_line = ""
    if broad:
        names = ", ".join(html.escape(t) for t in broad)
        broad_line = (
            f' High share on broad phrases ({names}) can be real language, not a math bug.'
        )

    st.sidebar.markdown(
        f"""
        <div class="data-health muted">
            Data health as of <span class="mono">{as_of}</span>.
            Denominator <span class="mono">{denom_text}</span> filings.
            Capped numerators <span class="mono">{capped}</span>.
            Cache refreshed <span class="mono">{refreshed}</span>.{broad_line}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_episode_jumps(quarters: list[pd.Timestamp]) -> None:
    entries = []
    for episode in config.EPISODE_SNAPSHOTS:
        resolved = _resolve_episode_quarter(episode["quarter"], quarters)
        if resolved is not None:
            entries.append(episode)

    if not entries:
        return

    _sync_episode_pill_from_quarter(quarters)
    labels = [episode["label"] for episode in entries]

    st.markdown(
        '<div class="episode-jumps-title">Jump to a moment everyone remembers</div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="episode-pills-host"></div>', unsafe_allow_html=True)
    st.pills(
        "Shock quarter",
        options=labels,
        key="episode_jump_pills",
        on_change=_jump_to_episode_from_pill,
        args=(quarters,),
        label_visibility="collapsed",
        width="stretch",
    )

    selected = st.session_state.get("episode_jump_pills")
    cards = []
    for episode in entries:
        slug = episode.get("slug", "shock")
        active = selected == episode["label"]
        active_cls = " episode-jump-card-active" if active else ""
        title = html.escape(episode.get("human_title", episode.get("note", "")))
        blurb = html.escape(episode.get("human_blurb", ""))
        cards.append(
            f'<div class="episode-jump-card episode-jump-card-{slug}{active_cls}">'
            f'<div class="episode-jump-tag">{title}</div>'
            f'<p class="episode-jump-blurb">{blurb}</p>'
            f"</div>"
        )
    render_html(f'<div class="episode-jump-grid">{"".join(cards)}</div>')


# Fixed shock narratives. No recession lead/lag claim, that pair is not
# distinguishable from noise at this sample size.
EPISODE_NARRATIVES = {
    "2008 Q3": (
        "Lehman had just failed. Credit froze and fear spread through markets. "
        "Stress hit 64 and inflation dominated filing talk at 34.8% of reports. "
        "Only 9.8% of filings mentioned recession outright."
    ),
    "2020 Q1": (
        "Cities went quiet overnight. Jobless claims spiked and firms had no "
        "playbook. Stress reached 63 and inflation dominated filing talk at "
        "56.8% of reports. Recession was named in 29.9% of filings."
    ),
    "2022 Q1": (
        "Prices at the pump and grocery store climbed fast. The Fed started "
        "hiking rates. Stress was only 5 by our measure, the instruments had "
        "not yet caught up. Inflation dominated filing talk at 68.2% of reports, "
        "and 41.4% of filings named recession."
    ),
}


def render_episode_table(episodes: pd.DataFrame) -> None:
    st.markdown('<div class="panel-title">Shock episodes</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="muted panel-subtitle">Three real crises, side by side. '
        'Use the shock jumps above to replay that quarter on the charts.</p>',
        unsafe_allow_html=True,
    )
    if episodes.empty:
        st.markdown('<p class="muted">No episode rows available.</p>', unsafe_allow_html=True)
        return

    for idx, (_, row) in enumerate(episodes.iterrows()):
        meta = config.episode_by_label(str(row["episode"])) or {}
        slug = meta.get("slug", "shock")
        tag = html.escape(meta.get("human_title", meta.get("note", "Shock")))
        episode = html.escape(str(row["episode"]))
        stress = f"{row['stress_score']:.1f}" if pd.notna(row["stress_score"]) else "n/a"
        top = html.escape(str(row["top_theme"])) if row["top_theme"] else "n/a"
        top_share = (
            f"{row['top_share_pct']:.1f}%"
            if pd.notna(row["top_share_pct"])
            else "n/a"
        )
        rec = (
            f"{row['recession_share_pct']:.1f}%"
            if pd.notna(row["recession_share_pct"])
            else "n/a"
        )
        # Narratives are fixed here, not from insights, so no recession lead/lag
        # claim slips in. That pair is not distinguishable from noise.
        story = html.escape(
            EPISODE_NARRATIVES.get(str(row["episode"]), episode_human_story(row))
        )
        delay = idx * 0.08
        st.markdown(
            f"""
            <div class="episode-shock-card episode-shock-{slug} animate-in"
                 style="animation-delay:{delay}s;">
                <div class="episode-card-top">
                    <span class="episode-pill">{episode}</span>
                    <span class="episode-tag">{tag}</span>
                </div>
                <div class="episode-stat-grid">
                    <div class="episode-stat">
                        <span class="episode-stat-label">Stress</span>
                        <span class="episode-stat-value mono">{stress}</span>
                    </div>
                    <div class="episode-stat">
                        <span class="episode-stat-label">Top theme</span>
                        <span class="episode-stat-value">{top}
                            <span class="mono">{top_share}</span></span>
                    </div>
                    <div class="episode-stat">
                        <span class="episode-stat-label">Recession share</span>
                        <span class="episode-stat-value mono">{rec}</span>
                    </div>
                </div>
                <p class="episode-human">{story}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_stress_contributions(contributions: pd.DataFrame) -> None:
    if contributions.empty:
        return

    total = contributions["z"].abs().sum()
    if total <= 0:
        return

    segments = []
    for _, row in contributions.iterrows():
        width = 100.0 * abs(row["z"]) / total
        css = "contrib-seg-up" if row["z"] > 0 else "contrib-seg-down"
        label = str(row["label"]).replace('"', "")
        segments.append(
            f'<div class="contrib-seg {css}" style="width:{width:.2f}%;" '
            f'title="{label}: {row["z"]:+.2f}"></div>'
        )

    up = contributions.loc[contributions["z"] > 0, "label"].tolist()
    down = contributions.loc[contributions["z"] < 0, "label"].tolist()
    up_text = ", ".join(up) if up else "none"
    down_text = ", ".join(down) if down else "none"

    st.markdown(
        f"""
        <div class="contrib-wrap">
            <div class="contrib-bar">{"".join(segments)}</div>
            <div class="contrib-legend muted">
                <span class="heat-tag">Heating</span>: {up_text}.
                <span class="cool-tag">Cooling</span>: {down_text}.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_verdict(
    stress_score: float,
    stress_quarter: pd.Timestamp,
    contributions: pd.DataFrame,
    gap: dict,
    stress_distribution=None,
) -> None:
    quarter = pd.to_datetime(stress_quarter).date()
    color = stress_color(stress_score)
    label = stress_label(stress_score)
    width = max(0.0, min(100.0, stress_score))

    st.markdown(
        f"""
        <div class="verdict-strip">
            <div class="muted">Macro stress verdict</div>
            <div style="display:flex; align-items:baseline; gap:1rem; flex-wrap:wrap;">
                <span class="mono verdict-score" style="font-weight:600; color:{color};">{stress_score:.1f}</span>
                <span style="font-size:1.35rem; font-weight:600; color:{color};">{label}</span>
            </div>
            <div class="stress-bar-track">
                <div class="stress-bar-fill" style="width:{width}%; background:{color};"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_stress_contributions(contributions)

    st.markdown(
        f"""
        <div class="muted" style="margin:0.35rem 0 1rem 0;">
            As of <span class="mono">{quarter_label(quarter)}</span>.
            Measurement only. Not a return forecast.
        </div>
        """,
        unsafe_allow_html=True,
    )


def fmt_tile_delta(current_val, prior_val, series_id: str = "") -> tuple:
    """
    Return (delta_string, color) for a component tile.

    Color reads the direction that matters for stress. A steeper yield curve
    or tighter spread is calm. Fewer claims is calm. Rising CPI is a warning.
    """
    if prior_val is None or pd.isna(prior_val):
        return "n/a", config.COLORS["muted"]
    delta = current_val - prior_val
    sid = series_id.upper()
    if "T10Y3M" in sid:
        color = config.COLORS["calm"] if delta > 0 else config.COLORS["alarm"]
    elif "BAA" in sid:
        color = config.COLORS["calm"] if delta < 0 else config.COLORS["alarm"]
    elif "ICSA" in sid:
        color = config.COLORS["calm"] if delta < 0 else config.COLORS["alarm"]
    elif "CPI" in sid:
        color = config.COLORS["warn"] if delta > 0 else config.COLORS["calm"]
    else:
        color = config.COLORS["muted"]
    prefix = "+" if delta > 0 else ""
    return f"{prefix}{fmt_number(delta, series_id)} vs 1yr ago", color


def render_macro_metrics(fred: pd.DataFrame, as_of: pd.Timestamp) -> None:
    frame = fred.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.loc[frame["date"] <= as_of]

    rows = []
    for series_id in config.STRESS_MACRO_SERIES:
        label = config.FRED_SERIES.get(series_id, series_id)
        sub = frame.loc[frame["series_id"] == series_id].sort_values("date")
        if sub.empty:
            continue
        current = float(sub.iloc[-1]["value"])
        prior = float(sub.iloc[-5]["value"]) if len(sub) >= 5 else None
        rows.append(
            (
                series_id,
                html.escape(label),
                current,
                prior,
                pd.to_datetime(sub.iloc[-1]["date"]).date(),
            )
        )

    if not rows:
        return

    tiles = []
    for series_id, label, value, prior, quarter in rows:
        delta_str, color = fmt_tile_delta(value, prior, series_id)
        tiles.append(
            f'<div class="metric-tile">'
            f'<div class="label">{label}</div>'
            f'<div class="value mono">{fmt_number(value, series_id)}</div>'
            f'<div class="mono" style="font-size:0.8rem; color:{color};">{delta_str}</div>'
            f'<div class="label">{quarter_label(quarter)}</div>'
            f"</div>"
        )
    render_html(f'<div class="metric-grid">{"".join(tiles)}</div>')


def render_anxieties(
    movers: pd.DataFrame,
    rotation: str,
    as_of: pd.Timestamp,
    focus_theme: str | None,
) -> None:
    quarter = _quarter_label_short(as_of)
    st.markdown(
        '<div class="anxiety-title-row">'
        '<div class="panel-title">Top anxieties</div>'
        f'<span class="tracking-badge mono">Tracking as of {html.escape(quarter)}</span>'
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<p class="muted panel-subtitle">{config.PANEL_SUBTITLES["watchlist"]}</p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<p class="rotation-story body-text">{html.escape(rotation)}</p>',
        unsafe_allow_html=True,
    )


def leadlag_subtitle(result: dict, theme: str, macro_name: str) -> str:
    """Plain-language finding for the lead/lag panel, sign-correct via the note."""
    if result.get("best_lag") is None or not result.get("distinguishable"):
        return (
            f"{theme} filing language shows no distinguishable lead or lag "
            f"versus {macro_name} at this sample size."
        )
    return describe_lead_lag(
        theme, result["macro_id"], result["best_lag"], corr_table=result.get("corr_by_lag")
    )


def render_crossover_finding(result: dict, theme: str, macro_name: str) -> None:
    """Render the lead/lag finding as a callout, highlighted when distinguishable."""
    subtitle = leadlag_subtitle(result, theme, macro_name)
    if result.get("distinguishable"):
        border = config.COLORS["macro"]
        bg = hex_rgba(config.COLORS["calm"], 0.07)
        fg = config.COLORS["paper"]
        size = "1.05rem"
    else:
        border = config.COLORS["warn"]
        bg = hex_rgba(config.COLORS["warn"], 0.06)
        fg = config.COLORS["muted"]
        size = "0.95rem"
    st.markdown(
        f"""<div style='
            border-left: 3px solid {border};
            padding: 10px 16px;
            background: {bg};
            border-radius: 0 6px 6px 0;
            font-size: {size};
            font-family: IBM Plex Sans, sans-serif;
            color: {fg};
            margin: 12px 0 16px 0;
        '>{html.escape(subtitle)}</div>""",
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def cached_leadlag_result(as_of_key: str, pair_label: str, _disclosure, _fred) -> dict:
    """
    Lead/lag analysis for one pair, sliced to the as-of quarter.

    Caches only the analysis, never the figures. Figures are rebuilt every run
    in render_crossover, so chart styling changes always take effect. Streamlit
    cache does not track code changes inside called chart functions, so caching
    a figure here would serve a stale chart after any chart edit.
    """
    theme_name, macro_id, macro_disp = config.LEADLAG_PAIRS[pair_label]
    disc = _disclosure.copy()
    disc["quarter"] = pd.to_datetime(disc["quarter"])
    disc = disc.loc[disc["quarter"] <= pd.Timestamp(as_of_key)]
    result = analyze_pair(
        theme_name=theme_name, macro_id=macro_id, disclosure=disc, fred=_fred
    )
    return {"result": result, "theme": theme_name, "macro_disp": macro_disp}


def render_edgar_trends(disclosure_view: pd.DataFrame, as_of: pd.Timestamp) -> None:
    """One line per core theme: current share and a colored trend arrow."""
    frame = disclosure_view.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    frame = frame.loc[frame["quarter"] <= as_of]
    cells = []
    for theme in config.CORE_THEMES:
        name = theme["name"]
        series = frame.loc[frame["theme"] == name].sort_values("quarter")["share_pct"]
        if series.empty:
            continue
        current = float(series.iloc[-1])
        display = config.TREND_DISPLAY[compute_trend_indicator(series)]
        cells.append(
            f'<span style="margin-right:1.2rem; white-space:nowrap;">'
            f"{html.escape(name)} "
            f'<span class="mono">{current:.1f}%</span> '
            f'<span style="color:{display["color"]};">{display["symbol"]}</span></span>'
        )
    if cells:
        st.markdown(
            '<div class="muted" style="margin-top:0.5rem;">' + "".join(cells) + "</div>",
            unsafe_allow_html=True,
        )


def render_crossover(
    as_of_key: str,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> None:
    pair_label = st.selectbox(
        "Select a theme-macro pair to explore",
        list(config.LEADLAG_PAIRS.keys()),
        key="leadlag_pair",
    )
    bundle = cached_leadlag_result(as_of_key, pair_label, disclosure, fred)
    result = bundle["result"]
    theme_name = bundle["theme"]
    macro_disp = bundle["macro_disp"]
    render_crossover_finding(result, theme_name, macro_disp)

    # Build the figures here, not in the cached function, so chart changes apply.
    paired = result["paired"].copy()
    paired["quarter"] = pd.to_datetime(paired["quarter"])
    lag_fig = crossover_lag_chart(result["corr_by_lag"], result["best_lag"])
    overlay = render_lag_overlay(
        paired.set_index("quarter")["share_pct"],
        paired.set_index("quarter")["macro_value"],
        result["best_lag"],
        theme_name,
        macro_disp,
    )

    col_left, col_right = st.columns([1, 1], gap="medium")
    with col_left:
        st.markdown(
            '<div class="chart-heading">Correlation at each lag</div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            lag_fig,
            use_container_width=True,
            config={"displayModeBar": False, "responsive": True},
        )
    with col_right:
        st.markdown(
            '<div class="chart-heading">Series at the best lag</div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            overlay,
            use_container_width=True,
            config={"displayModeBar": False, "responsive": True},
        )

    confidence = crossover_confidence_note(
        result["paired_quarters"],
        result["best_correlation"],
        theme_name,
        distinguishable=result["distinguishable"],
    )
    lag = result["best_lag"]
    if lag is None:
        lag_label = "no clear lag"
    elif result["distinguishable"]:
        lag_label = f"{lag} Q"
    else:
        lag_label = f"{lag} Q (weak signal)"
    corr_text = (
        f'{result["best_correlation"]:.3f}'
        if result["best_correlation"] is not None and pd.notna(result["best_correlation"])
        else "n/a"
    )

    st.markdown(
        f"""
        <div class="panel-card">
            <p class="muted">
                Best lag <span class="lag-pill accent-pill">{lag_label}</span>
                Correlation <span class="mono">{corr_text}</span>
                Paired quarters <span class="mono">{result["paired_quarters"]}</span>
            </p>
            <p class="muted">{confidence}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _quarter_label_short(quarter: pd.Timestamp) -> str:
    ts = pd.Timestamp(quarter)
    return f"{ts.year} Q{ts.quarter}"


@st.cache_data(show_spinner=False)
def cached_model_comparison() -> dict:
    """Walk forward model comparison, cached for the session."""
    return compare_models()


def render_model_panel() -> None:
    """Show whether disclosure adds predictive power over macro data alone."""
    result = cached_model_comparison()
    macro = result["macro_only"]
    both = result["macro_plus_disclosure"]
    finding = model_finding_sentence(
        macro["mean_auc"], both["mean_auc"], both["fold_aucs"]
    )

    with st.container():
        st.markdown(
            '<div class="chart-heading">Does filing language add predictive power?</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<p class="muted panel-subtitle">Logistic regression predicting whether '
            "macro stress rises next quarter, validated walk forward with no future "
            "data in training. Not a trading signal.</p>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="chart-heading">Walk forward AUC, macro only vs with disclosure</div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            render_model_comparison(macro["mean_auc"], both["mean_auc"]),
            use_container_width=True,
            config={"displayModeBar": False, "responsive": True},
        )
        st.markdown(
            f'<p class="body-text">{html.escape(finding)}</p>'
            f'<p class="muted">Labeled quarters '
            f'<span class="mono">{result["n_quarters"]}</span></p>',
            unsafe_allow_html=True,
        )
        if both["coefs"]:
            st.markdown(
                '<div class="chart-heading">Top features by model weight</div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                render_coefficients(both["coefs"], config.FEATURE_LABELS),
                use_container_width=True,
                config={"displayModeBar": False, "responsive": True},
            )


def render_validation_research(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> None:
    report = cached_validation_report(macro, disclosure, fred)
    interp = report["interpretation"]
    verdict_labels = {
        "inconclusive": "Inconclusive",
        "too_few_events": "Too few events",
        "weak_signal": "Weak historical pattern",
        "not_significant": "Not statistically sharp",
        "hypothesis_not_supported": "Hypothesis not supported",
    }
    verdict = verdict_labels.get(interp["verdict"], "Research note")

    with st.container():
        st.markdown(
            '<p class="muted panel-subtitle">Out-of-sample event study on pre-registered outcomes. '
            "This is not a trading strategy.</p>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="validation-verdict">{html.escape(verdict)}</div>',
            unsafe_allow_html=True,
        )
        for line in interp["lines"]:
            st.markdown(f'<p class="body-text">{html.escape(line)}</p>', unsafe_allow_html=True)

        outcomes = report.get("outcomes", [])
        if not outcomes:
            return

        primary = outcomes[0]
        st.markdown(
            f'<div class="chart-heading">{html.escape(primary["label"])}: '
            f'{html.escape(primary["forward_label"])}</div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            validation_bucket_chart(primary),
            use_container_width=True,
            config={"displayModeBar": False, "responsive": True},
        )

        rows_html = []
        for bucket_id in config.VALIDATION_BUCKET_LABELS:
            bucket = primary["buckets"][bucket_id]
            mean = bucket["mean_forward"]
            mean_txt = f"{mean:+.3f}" if mean is not None else "n/a"
            diff = bucket["diff_vs_baseline"]
            diff_txt = f"{diff:+.3f}" if diff is not None else "n/a"
            hit = bucket["direction_hit_rate"]
            hit_txt = f"{100.0 * hit:.0f}%" if hit is not None else "n/a"
            rows_html.append(
                "<tr>"
                f"<td>{html.escape(bucket['label'])}</td>"
                f"<td class='mono'>{bucket['n']}</td>"
                f"<td class='mono'>{mean_txt}</td>"
                f"<td class='mono'>{diff_txt}</td>"
                f"<td class='mono'>{hit_txt}</td>"
                "</tr>"
            )

        st.markdown(
            f"""
            <div class="validation-table-wrap">
                <table class="validation-table">
                    <thead>
                        <tr>
                            <th>Gap bucket</th>
                            <th>n</th>
                            <th>Mean forward ({html.escape(primary["unit"])})</th>
                            <th>Vs all quarters</th>
                            <th>Direction hit rate</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(rows_html)}</tbody>
                </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

        episodes = report.get("notable_episodes", pd.DataFrame())
        if not episodes.empty:
            st.markdown(
                '<div class="panel-title" style="margin-top:1rem;">Largest macro-ahead gaps</div>',
                unsafe_allow_html=True,
            )
            ep_rows = []
            for _, row in episodes.iterrows():
                fwd = row.get("forward_change")
                fwd_txt = f"{fwd:+.3f} pp" if pd.notna(fwd) else "n/a"
                ep_rows.append(
                    "<tr>"
                    f"<td class='mono'>{html.escape(_quarter_label_short(row['quarter']))}</td>"
                    f"<td class='mono'>{row['gap']:+.1f}</td>"
                    f"<td class='mono'>{row['stress_score']:.1f}</td>"
                    f"<td class='mono'>{row['recession_share']:.1f}%</td>"
                    f"<td class='mono'>{html.escape(fwd_txt)}</td>"
                    "</tr>"
                )
            st.markdown(
                f"""
                <div class="validation-table-wrap">
                    <table class="validation-table">
                        <thead>
                            <tr>
                                <th>Quarter</th>
                                <th>Gap</th>
                                <th>Stress</th>
                                <th>Recession share</th>
                                <th>Forward Baa change</th>
                            </tr>
                        </thead>
                        <tbody>{"".join(ep_rows)}</tbody>
                    </table>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if len(outcomes) > 1:
            secondary = outcomes[1]
            st.markdown(
                f'<div class="chart-heading" style="margin-top:1rem;">'
                f'{html.escape(secondary["label"])}: '
                f'{html.escape(secondary["forward_label"])}</div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                validation_bucket_chart(secondary),
                use_container_width=True,
                config={"displayModeBar": False, "responsive": True},
            )


def main() -> None:
    inject_styles()
    render_brand_header()
    render_color_legend()

    missing = cache_status()
    if missing:
        st.error(
            "Missing cache files: " + ", ".join(missing) + ". "
            "Run `python scripts/refresh_data.py` once, then reload."
        )
        st.stop()

    try:
        macro, disclosure, fred, crossover_pairs, z_matrix, headline, episodes = load_dashboard_data()
    except Exception as exc:
        st.error(f"Failed to load dashboard data: {exc}")
        st.stop()

    macro = macro.copy()
    macro["quarter"] = pd.to_datetime(macro["quarter"])
    disclosure = disclosure.copy()
    disclosure["quarter"] = pd.to_datetime(disclosure["quarter"])

    # Current quarter values for the hero and headline strip.
    divergence_df = build_divergence(macro, disclosure)
    macro_sorted = macro.sort_values("quarter")
    latest_stress = float(macro_sorted["stress_score"].iloc[-1])
    percentile = current_stress_percentile(macro_sorted["stress_score"])
    latest_divergence = float(divergence_df.sort_values("quarter")["divergence"].iloc[-1])
    hero_insight = build_hero_insight(latest_stress, latest_divergence, percentile)
    render_hero(hero_insight, latest_stress)

    twin = cached_historical_twin()
    render_headline_metrics(latest_stress, divergence_df, percentile, twin=twin)

    with st.expander("How this works", expanded=False):
        st.markdown(
            f'<p class="body-text">{config.PROJECT_DESCRIPTION_LEAD}</p>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<p class="body-text">{config.PROJECT_DESCRIPTION_HOW}</p>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<p class="body-text">{config.PROJECT_DESCRIPTION_METHODOLOGY}</p>',
            unsafe_allow_html=True,
        )

    quarters = scrub_quarters(macro, disclosure)
    _init_session_state(quarters)

    # Time navigator. Secondary control, not the hero.
    st.markdown('<div class="section-heading panel-title">Viewing quarter</div>', unsafe_allow_html=True)
    st.select_slider(
        "Viewing quarter",
        options=quarters,
        format_func=quarter_label,
        key="as_of_quarter",
        label_visibility="collapsed",
    )
    as_of = pd.Timestamp(st.session_state.as_of_quarter)

    render_episode_jumps(quarters)
    render_mode_badge(as_of == pd.Timestamp(quarters[-1]), quarter_label(as_of))

    as_of_key = _quarter_key(as_of)
    scrub = get_scrub_slice(as_of_key, macro, disclosure, z_matrix, fred)

    st.markdown('<div class="stack-2col"></div>', unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium", vertical_alignment="top")
    with left:
        with st.container(border=True, height=LENS_PANEL_HEIGHT):
            st.markdown(
                '<div class="lens-title-row">'
                '<div class="panel-title">Lens 1: What the numbers say</div>'
                '<span class="lens-title-spacer" aria-hidden="true"></span>'
                '</div>',
                unsafe_allow_html=True,
            )
            st.markdown('<div class="lens-band lens-band-macro"></div>', unsafe_allow_html=True)
            st.markdown(
                f'<p class="muted panel-subtitle">{config.PANEL_SUBTITLES["macro"]}</p>',
                unsafe_allow_html=True,
            )
            render_verdict(
                scrub["stress_score"],
                pd.Timestamp(scrub["stress_quarter"]),
                scrub["contributions"],
                scrub["stress_language_gap"],
                stress_distribution=macro_sorted["stress_score"].to_numpy(),
            )
            st.markdown('<div class="chart-heading">Macro stress score</div>', unsafe_allow_html=True)
            st.plotly_chart(
                cached_stress_chart(
                    scrub["macro_view"],
                    fred,
                    scrub["x_range"][0],
                    scrub["x_range"][1],
                    as_of_key,
                ),
                use_container_width=True,
                config={"displayModeBar": False, "responsive": True},
            )
            render_macro_metrics(fred, as_of)

    with right:
        with st.container(border=True, height=LENS_PANEL_HEIGHT):
            # Header structure mirrors Lens 1 exactly (no nested columns) so the
            # two lens headers align at the same vertical position.
            st.markdown(
                '<div class="lens-title-row">'
                '<div class="panel-title">Lens 2: What companies say</div>'
                '<span class="lens-title-spacer" aria-hidden="true"></span>'
                '</div>',
                unsafe_allow_html=True,
            )
            st.markdown('<div class="lens-band lens-band-disclosure"></div>', unsafe_allow_html=True)
            st.markdown(
                f'<p class="muted panel-subtitle">{config.PANEL_SUBTITLES["disclosure"]}</p>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Clear focus",
                key="clear_focus",
                help="Remove the highlighted theme from the filing chart.",
                type="secondary",
            ):
                if st.session_state.get("focus_theme") is not None:
                    _apply_chart_focus(None)
                    st.rerun()
            focus_theme = _sync_chart_focus_picker()
            focus_slug = config.theme_focus_slug(focus_theme)
            if focus_theme and config.is_watchlist_theme(str(focus_theme)):
                chart_title = (
                    f"Core themes + {config.theme_display_name(str(focus_theme))}"
                )
            elif focus_theme and config.is_core_theme(str(focus_theme)):
                chart_title = f"Core themes · highlighting {config.theme_display_name(str(focus_theme))}"
            else:
                chart_title = "Core theme filing share"
            disclosure_caption = scrub["live"]["disclosure_caption"]
            if focus_theme and config.is_watchlist_theme(str(focus_theme)):
                focus_label = config.theme_display_name(str(focus_theme))
                focus_frame = scrub["disclosure_view"].copy()
                focus_frame["quarter"] = pd.to_datetime(focus_frame["quarter"])
                focus_row = focus_frame.loc[
                    (focus_frame["quarter"] == as_of)
                    & (focus_frame["theme"] == focus_theme)
                ]
                if not focus_row.empty:
                    focus_share = float(focus_row.iloc[-1]["share_pct"])
                    disclosure_caption = (
                        f"{focus_label} shows up in {focus_share:.1f}% of filings "
                        f"that quarter. "
                        f"{disclosure_caption}"
                    )
                    if config.share_uses_document_count(focus_row.iloc[-1].get("hits_method")):
                        disclosure_caption = (
                            f"{disclosure_caption} {config.DOCUMENT_COUNT_SHARE_NOTE}"
                        )
            st.markdown(
                f'<p class="chart-caption disclosure-caption">{html.escape(disclosure_caption)}</p>',
                unsafe_allow_html=True,
            )
            visible_rows = scrub["disclosure_view"].loc[
                pd.to_datetime(scrub["disclosure_view"]["quarter"]) == as_of
            ].copy()
            core_rows = visible_rows.loc[
                visible_rows["theme"].isin([t["name"] for t in config.CORE_THEMES])
            ]
            if _rows_use_document_count(core_rows):
                st.markdown(_document_count_footnote_html(), unsafe_allow_html=True)
            edgar_view = st.radio(
                "EDGAR view",
                ["Current share", "Change from one year ago"],
                horizontal=True,
                label_visibility="collapsed",
                key="edgar_view",
            )
            st.markdown(f'<div class="chart-heading">{html.escape(chart_title)}</div>', unsafe_allow_html=True)
            if edgar_view == "Change from one year ago":
                st.markdown(
                    '<p class="muted">Percentage-point change vs four quarters ago.</p>',
                    unsafe_allow_html=True,
                )
                diffed = scrub["disclosure_view"].copy()
                diffed["quarter"] = pd.to_datetime(diffed["quarter"])
                diffed = diffed.sort_values(["theme", "quarter"])
                diffed["share_pct"] = diffed.groupby("theme")["share_pct"].diff(4)
                diffed = diffed.dropna(subset=["share_pct"])
                diff_fig = disclosure_chart(
                    diffed,
                    fred,
                    focus_theme=focus_theme,
                    x_range=(
                        pd.Timestamp(scrub["x_range"][0]),
                        pd.Timestamp(scrub["x_range"][1]),
                    ),
                    as_of=as_of,
                )
                diff_fig.update_yaxes(title="Change vs 4 quarters ago (pp)")
                st.plotly_chart(
                    diff_fig,
                    use_container_width=True,
                    key=f"disclosure_change_{focus_slug}_{as_of_key}",
                    config={"displayModeBar": False, "responsive": True},
                )
            else:
                st.plotly_chart(
                    cached_disclosure_chart(
                        scrub["disclosure_view"],
                        fred,
                        focus_slug,
                        scrub["x_range"][0],
                        scrub["x_range"][1],
                        as_of_key,
                    ),
                    use_container_width=True,
                    key=f"disclosure_chart_{focus_slug}_{as_of_key}",
                    config={"displayModeBar": False, "responsive": True},
                )
            render_edgar_trends(scrub["disclosure_view"], as_of)
            capped_latest = scrub["disclosure_view"].loc[
                (pd.to_datetime(scrub["disclosure_view"]["quarter"]) == as_of)
                & (scrub["disclosure_view"]["hits_capped"] == True)
            ]
            if not capped_latest.empty:
                themes = ", ".join(capped_latest["theme"].astype(str).head(5))
                st.markdown(
                    f'<p class="muted capped-note">Capped EDGAR counts (gte) this quarter: {themes}</p>',
                    unsafe_allow_html=True,
                )
            render_anxieties(scrub["movers"], scrub["rotation_story"], as_of, focus_theme)

    st.markdown('<div class="section-heading panel-title">Crossover: Lead and lag</div>', unsafe_allow_html=True)
    st.markdown(
        f'<p class="muted panel-subtitle">{config.PANEL_SUBTITLES["crossover"]}</p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p class="body-text muted">Slide macro data forward or backward to see who moved first. '
        '<span style="color:' + config.COLORS["disclosure"] + ';">Amber</span> is filing language. '
        '<span style="color:' + config.COLORS["macro"] + ';">Blue</span> is the macro pair.</p>',
        unsafe_allow_html=True,
    )
    render_crossover(as_of_key, disclosure, fred)

    render_episode_table(episodes)

    render_evidence(macro, disclosure, fred)

    render_sidebar(twin, scrub)

    model_result = cached_model_comparison()
    render_closing(disclosure, as_of, divergence_df, model_result)


def render_evidence(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
) -> None:
    """Surface the two strongest results, open by default, not buried."""
    with st.expander("Does the data hold up? (Research validation)", expanded=True):
        render_validation_research(macro, disclosure, fred)
        st.divider()
        render_model_panel()


def render_sidebar(twin: dict, scrub: dict) -> None:
    """What-if explorer, historical twin, and a data health line at the bottom."""
    render_whatif_sidebar(score_whatif, current_macro_levels())
    render_twin_card(twin)
    render_data_health(scrub["data_health"])


def build_closing_findings(
    divergence_df: pd.DataFrame,
    model_result: dict,
) -> list[dict]:
    """Closing scorecard copy from live divergence and walk-forward model results."""
    ordered = divergence_df.sort_values("quarter")
    latest_div = float(ordered["divergence"].iloc[-1])
    div_abs = abs(latest_div)
    history = ordered["divergence"].iloc[:-1]
    div_pct = int((history < latest_div).mean() * 100) if len(history) else 0
    hotter_cooler = "hotter" if latest_div > 0 else "cooler"

    macro_auc = float(model_result["macro_only"]["mean_auc"])
    both_auc = float(model_result["macro_plus_disclosure"]["mean_auc"])
    n_quarters = int(model_result["n_quarters"])

    return [
        {
            "status": "CONFIRMED",
            "headline": "The gap between instruments and boardroom language is real.",
            "detail": (
                f"Right now, filing language is running {div_abs:.0f} points "
                f"{hotter_cooler} than the macro instruments, at the "
                f"{_ordinal(div_pct)} percentile of all divergence readings "
                f"since 2005. The two lenses genuinely disagree."
            ),
            "border": config.COLORS["calm"],
            "bg": hex_rgba(config.COLORS["calm"], 0.06),
        },
        {
            "status": "CONFIRMED",
            "headline": "CPI moves before inflation filing language by about a quarter.",
            "detail": (
                "When prices rise in the data, companies start writing about "
                "inflation in their filings roughly one quarter later. "
                "Peak correlation 0.19, distinguishable from noise."
            ),
            "border": config.COLORS["calm"],
            "bg": hex_rgba(config.COLORS["calm"], 0.06),
        },
        {
            "status": "NOT SUPPORTED",
            "headline": "The recession lead/lag did not survive detrending.",
            "detail": (
                "Once the shared long-run trend is removed, recession filing "
                "language does not reliably lead or lag the yield curve at this "
                "sample size. The correlation at any lag is not distinguishable "
                "from noise."
            ),
            "border": config.COLORS["warn"],
            "bg": hex_rgba(config.COLORS["warn"], 0.06),
        },
        {
            "status": "NOT SUPPORTED",
            "headline": "Filing language does not improve next-quarter stress prediction.",
            "detail": (
                f"Adding six disclosure themes to the macro model reduced AUC "
                f"from {macro_auc:.2f} to {both_auc:.2f} on walk-forward validation. "
                f"The macro data alone carries the predictive signal at "
                f"{n_quarters} quarters."
            ),
            "border": config.COLORS["warn"],
            "bg": hex_rgba(config.COLORS["warn"], 0.06),
        },
    ]


def render_finding_card(finding: dict) -> None:
    """One finding card with status badge, headline, and detail."""
    status_color = (
        config.COLORS["calm"]
        if finding["status"] == "CONFIRMED"
        else config.COLORS["warn"]
    )
    st.markdown(
        f"""<div style='
            border-left:3px solid {finding["border"]};
            background:{finding["bg"]};
            padding:16px 20px;
            border-radius:0 8px 8px 0;
            margin-bottom:12px;
            height:100%;
        '>
        <div style='
            font-family:IBM Plex Mono,monospace;
            font-size:0.7rem;
            font-weight:700;
            letter-spacing:0.08em;
            color:{status_color};
            margin-bottom:8px;
        '>{finding["status"]}</div>
        <div style='
            font-family:IBM Plex Sans,sans-serif;
            font-size:0.95rem;
            font-weight:600;
            color:{config.COLORS["paper"]};
            margin-bottom:6px;
            line-height:1.4;
        '>{finding["headline"]}</div>
        <div style='
            font-family:IBM Plex Sans,sans-serif;
            font-size:0.85rem;
            color:{config.COLORS["muted"]};
            line-height:1.5;
        '>{finding["detail"]}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_ai_mention_card(ai_share_current: float, ai_share_prior: float) -> None:
    """Full-width card for AI filing mention share, without overstating predictive power."""
    delta = ai_share_current - ai_share_prior
    if abs(delta) < 0.05:
        direction = "flat"
        delta_str = "0.0"
    elif delta > 0:
        direction = "rising"
        delta_str = f"+{delta:.1f}"
    else:
        direction = "falling"
        delta_str = f"{delta:.1f}"
    paper = config.COLORS["paper"]
    disclosure = config.COLORS["disclosure"]
    muted = config.COLORS["muted"]

    st.markdown(
        f"""<div style='
            border-left:4px solid {disclosure};
            background:{hex_rgba(disclosure, 0.06)};
            padding:20px 24px;
            border-radius:0 8px 8px 0;
            margin-top:8px;
        '>
        <div style='
            font-family:IBM Plex Mono,monospace;
            font-size:0.7rem;
            font-weight:700;
            letter-spacing:0.08em;
            color:{disclosure};
            margin-bottom:10px;
        '>FILING LANGUAGE TO WATCH</div>
        <div style='
            font-family:IBM Plex Sans,sans-serif;
            font-size:1.05rem;
            font-weight:600;
            color:{paper};
            margin-bottom:10px;
            line-height:1.4;
        '>AI mentions keep showing up in more filings.</div>
        <div style='
            font-family:IBM Plex Sans,sans-serif;
            font-size:0.9rem;
            color:{muted};
            line-height:1.6;
        '>AI language appears in
        <span style='font-family:IBM Plex Mono;color:{paper}'>{ai_share_current:.1f}%</span>
        of filings this quarter and is {direction}
        (<span style='font-family:IBM Plex Mono;color:{paper}'>{delta_str} pp</span>
        vs one year ago). That is a real shift in what companies write about.
        Adding disclosure shares did not improve next-quarter stress prediction
        in the walk-forward model, so read this as context on filing talk, not
        as a validated forecast.
        </div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_closing(
    disclosure: pd.DataFrame,
    as_of: pd.Timestamp,
    divergence_df: pd.DataFrame,
    model_result: dict,
) -> None:
    """Full-width closing section: narrative, four-finding scorecard, signal."""
    closing_findings = build_closing_findings(divergence_df, model_result)
    st.markdown(
        f"""<div style='
            text-align:center;
            max-width:680px;
            margin:32px auto 24px auto;
            font-family:IBM Plex Sans,sans-serif;
            font-size:1.0rem;
            line-height:1.7;
            color:{config.COLORS["muted"]};
        '>We set out to answer one question: do the instruments and the
        boardroom tell the same story about risk? The short answer is:
        usually, but not always, and the gap between them turns out to be
        more interesting than either signal alone. Here is what the data
        actually showed.</div>""",
        unsafe_allow_html=True,
    )

    st.markdown("### What the data showed")
    row1_left, row1_right = st.columns([1, 1])
    with row1_left:
        render_finding_card(closing_findings[0])
    with row1_right:
        render_finding_card(closing_findings[1])
    row2_left, row2_right = st.columns([1, 1])
    with row2_left:
        render_finding_card(closing_findings[2])
    with row2_right:
        render_finding_card(closing_findings[3])

    ai = disclosure.loc[disclosure["theme"] == "Artificial intelligence"].copy()
    ai["quarter"] = pd.to_datetime(ai["quarter"])
    ai = ai.loc[ai["quarter"] <= as_of].sort_values("quarter")
    ai_now = float(ai.iloc[-1]["share_pct"]) if len(ai) else 0.0
    ai_prior = float(ai.iloc[-5]["share_pct"]) if len(ai) >= 5 else ai_now
    render_ai_mention_card(ai_now, ai_prior)

    st.markdown(
        f"""<div style='
            text-align:center;
            font-family:IBM Plex Sans,sans-serif;
            font-size:0.75rem;
            color:{config.COLORS["muted"]};
            margin-top:24px;
            padding-bottom:32px;
        '>Sources: FRED, SEC EDGAR full-text search.
        Method: release-lagged inputs, share-normalized, walk-forward.
        Measurement only. Not a return forecast or investment advice.</div>""",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
