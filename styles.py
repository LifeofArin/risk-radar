"""Design tokens and CSS for the Risk Radar dashboard."""

from __future__ import annotations

import streamlit as st

import config


def hex_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def hex_rgba(hex_color: str, alpha: float) -> str:
    red, green, blue = hex_rgb(hex_color)
    return f"rgba({red}, {green}, {blue}, {alpha})"


def lerp_hex(color_a: str, color_b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ar, ag, ab = hex_rgb(color_a)
    br, bg, bb = hex_rgb(color_b)
    red = int(ar + (br - ar) * t)
    green = int(ag + (bg - ag) * t)
    blue = int(ab + (bb - ab) * t)
    return f"#{red:02x}{green:02x}{blue:02x}"


def stress_color(score: float) -> str:
    """Map a 0 to 100 stress score through calm, watch, and alarm."""
    if score <= 50:
        return lerp_hex(config.COLORS["calm"], config.COLORS["warn"], score / 50.0)
    return lerp_hex(config.COLORS["warn"], config.COLORS["alarm"], (score - 50.0) / 50.0)


def stress_label(score: float) -> str:
    if score < 34:
        return "Calm"
    if score < 67:
        return "Watch"
    return "Alarm"


def sparkline_color(change_pp: float) -> str:
    """Trend hue for watchlist sparklines."""
    if change_pp > config.ROTATION_FLAT_PP:
        return config.COLORS["alarm"]
    if change_pp < -config.ROTATION_FLAT_PP:
        return config.COLORS["macro"]
    return config.COLORS["muted"]


def inject_styles() -> None:
    c = config.COLORS
    f = config.FONTS
    interactive_bg = hex_rgba(c["interactive"], 0.1)
    interactive_border = hex_rgba(c["interactive"], 0.45)
    macro_bg = hex_rgba(c["macro"], 0.08)
    disclosure_bg = hex_rgba(c["disclosure"], 0.08)
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;600&family=Space+Grotesk:wght@500;700&display=swap');

        @keyframes fadeSlideUp {{
            from {{ opacity: 0; transform: translateY(14px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        @keyframes livePulse {{
            0%, 100% {{ opacity: 1; transform: scale(1); }}
            50% {{ opacity: 0.45; transform: scale(0.85); }}
        }}

        @keyframes borderGlow {{
            0%, 100% {{ border-left-color: {c["interactive"]}; }}
            50% {{ border-left-color: {hex_rgba(c["interactive"], 0.45)}; }}
        }}

        @keyframes brandShimmer {{
            0%, 100% {{ box-shadow: 0 0 14px {hex_rgba(c["macro"], 0.35)}; }}
            50% {{ box-shadow: 0 0 22px {hex_rgba(c["disclosure"], 0.4)}; }}
        }}

        @keyframes meshDrift {{
            0% {{ background-position: 0% 0%, 100% 0%, 50% 100%; }}
            100% {{ background-position: 6% 4%, 94% 2%, 48% 96%; }}
        }}

        .animate-in {{
            animation: fadeSlideUp 0.55s ease both;
        }}

        @media (prefers-reduced-motion: reduce) {{
            .animate-in, .live-dot, .brand-mark, .live-brief {{
                animation: none !important;
            }}
        }}

        #MainMenu, footer, header {{visibility: hidden;}}
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        section.main {{
            overflow-x: clip;
            max-width: 100%;
        }}

        .block-container {{
            padding-top: 1.25rem;
            padding-left: 1.25rem;
            padding-right: 1.25rem;
            max-width: 1180px;
        }}

        section.main div[data-testid="stHorizontalBlock"] {{
            width: 100% !important;
            align-items: flex-start !important;
            gap: 1rem !important;
        }}

        section.main div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
            min-width: 0 !important;
            overflow: hidden;
        }}

        .stApp {{
            background-color: {c["ink"]};
            background-image:
                radial-gradient(ellipse 90% 60% at 50% -15%, {hex_rgba(c["macro"], 0.09)} 0%, transparent 55%),
                radial-gradient(ellipse 55% 45% at 100% 5%, {hex_rgba(c["disclosure"], 0.07)} 0%, transparent 50%),
                radial-gradient(ellipse 45% 35% at 0% 90%, {hex_rgba(c["alarm"], 0.05)} 0%, transparent 45%),
                {c["ink"]};
            background-size: 120% 120%, 110% 110%, 100% 100%;
            animation: meshDrift 28s ease-in-out infinite alternate;
            color: {c["paper"]};
        }}

        h1, h2, h3, h4 {{
            font-family: '{f["heading"]}', sans-serif !important;
            color: {c["paper"]} !important;
            letter-spacing: -0.02em;
        }}

        p, li, label, .stMarkdown, span {{
            font-family: '{f["body"]}', sans-serif;
        }}

        .mono {{
            font-family: '{f["mono"]}', monospace !important;
        }}

        .brand-bar {{
            display: flex;
            align-items: center;
            gap: 0.65rem;
            margin-bottom: 0.35rem;
        }}

        .brand-mark {{
            width: 2rem;
            height: 2rem;
            border-radius: 9px;
            background: linear-gradient(135deg, {c["macro"]} 0%, {c["disclosure"]} 100%);
            animation: brandShimmer 4s ease-in-out infinite;
        }}

        .brand-title {{
            font-family: '{f["heading"]}', sans-serif;
            font-size: 1.55rem;
            font-weight: 700;
            color: {c["paper"]};
            letter-spacing: -0.03em;
        }}

        .verdict-strip {{
            background: linear-gradient(145deg, {c["panel_raised"]} 0%, {c["panel"]} 100%);
            border: 1px solid {c["border"]};
            border-radius: 16px;
            padding: 1.5rem 1.75rem;
            margin-bottom: 1.25rem;
            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.18);
        }}

        .panel-card {{
            background: {c["panel_raised"]};
            border: 1px solid {c["border"]};
            border-radius: 14px;
            padding: 1.1rem 1.25rem;
            margin-bottom: 1rem;
            height: 100%;
        }}

        .panel-title {{
            font-family: '{f["heading"]}', sans-serif;
            font-size: 1.05rem;
            font-weight: 600;
            margin-bottom: 0.35rem;
            color: {c["paper"]};
        }}

        .panel-subtitle {{
            margin: 0 0 0.75rem 0;
            line-height: 1.45;
        }}

        .section-heading {{
            font-size: 1.15rem;
            margin: 1.5rem 0 0.65rem;
        }}

        .muted {{
            color: {c["muted"]};
            font-size: 0.88rem;
        }}

        .body-text {{
            font-family: '{f["body"]}', sans-serif;
            font-size: 0.95rem;
            color: {c["paper"]};
            margin-bottom: 0.75rem;
        }}

        .hero-question {{
            font-family: '{f["heading"]}', sans-serif;
            font-size: 1.65rem;
            font-weight: 600;
            line-height: 1.32;
            color: {c["paper"]};
            margin: 0.35rem 0 0.5rem 0;
        }}

        .hero-finding {{
            border-left: 3px solid {c["interactive"]};
            padding-left: 0.85rem;
            margin: 0 0 1.25rem 0;
            font-size: 1rem;
            line-height: 1.45;
            color: {c["paper"]};
        }}

        .app-intro {{
            font-size: 0.95rem;
            line-height: 1.55;
            margin: 0 0 0.85rem 0;
            max-width: 52rem;
            color: {c["muted"]};
        }}

        .live-brief {{
            background: linear-gradient(145deg, {c["panel_raised"]} 0%, {c["panel"]} 100%);
            border: 1px solid {c["border"]};
            border-left: 4px solid {c["interactive"]};
            border-radius: 16px;
            padding: 1.15rem 1.3rem;
            margin: 0.85rem 0 1rem 0;
            box-shadow: 0 8px 22px rgba(0, 0, 0, 0.14);
            animation: borderGlow 3.5s ease-in-out infinite;
        }}

        .live-badge {{
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {c["interactive"]};
            margin-bottom: 0.65rem;
        }}

        .live-dot {{
            width: 0.5rem;
            height: 0.5rem;
            border-radius: 999px;
            background: {c["interactive"]};
            box-shadow: 0 0 10px {hex_rgba(c["interactive"], 0.65)};
            animation: livePulse 1.6s ease-in-out infinite;
        }}

        .live-story-grid {{
            display: grid;
            gap: 0.55rem;
            margin-top: 0.75rem;
        }}

        .live-story-card {{
            display: flex;
            gap: 0.7rem;
            align-items: flex-start;
            padding: 0.65rem 0.8rem;
            border-radius: 10px;
            background: {hex_rgba(c["ink"], 0.45)};
            border: 1px solid {c["border_subtle"]};
            transition: border-color 0.2s ease, transform 0.2s ease;
        }}

        .live-story-card:hover {{
            border-color: {hex_rgba(c["interactive"], 0.4)};
            transform: translateX(3px);
        }}

        .live-story-num {{
            flex-shrink: 0;
            width: 1.35rem;
            height: 1.35rem;
            border-radius: 999px;
            background: {interactive_bg};
            border: 1px solid {interactive_border};
            color: {c["interactive"]};
            font-size: 0.72rem;
            font-weight: 700;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-family: '{f["mono"]}', monospace;
        }}

        .live-story-text {{
            font-size: 0.9rem;
            line-height: 1.5;
            color: {c["paper"]};
        }}

        .live-lead {{
            font-size: 1.05rem;
            font-weight: 600;
            margin-bottom: 0.55rem !important;
            color: {c["paper"]};
        }}

        .live-bullets {{
            margin: 0;
            padding-left: 1.15rem;
            line-height: 1.55;
            color: {c["paper"]};
        }}

        .live-bullets li {{
            margin-bottom: 0.4rem;
        }}

        .episode-jumps-title {{
            font-family: '{f["heading"]}', sans-serif;
            font-size: 0.92rem;
            font-weight: 600;
            color: {c["paper"]};
            margin: 0.5rem 0 0.65rem 0;
        }}

        div[data-testid="column"]:has(.episode-jump-marker) .stButton > button {{
            width: 100% !important;
            background: linear-gradient(
                145deg,
                {hex_rgba(c["panel_raised"], 0.95)} 0%,
                {hex_rgba(c["panel"], 0.92)} 100%
            ) !important;
            color: {c["paper"]} !important;
            border: 1px solid {c["border"]} !important;
            border-radius: 12px !important;
            padding: 0.55rem 0.75rem !important;
            font-weight: 700 !important;
            font-size: 0.95rem !important;
            transition: all 0.2s ease !important;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2) !important;
        }}

        div[data-testid="column"]:has(.episode-jump-marker) .stButton > button p {{
            color: {c["paper"]} !important;
            font-weight: 700 !important;
        }}

        div[data-testid="column"]:has(.episode-jump-gfc) .stButton > button {{
            border-color: {hex_rgba(c["alarm"], 0.55)} !important;
            background: linear-gradient(
                145deg,
                {hex_rgba(c["alarm"], 0.18)} 0%,
                {hex_rgba(c["panel_raised"], 0.95)} 100%
            ) !important;
        }}

        div[data-testid="column"]:has(.episode-jump-covid) .stButton > button {{
            border-color: {hex_rgba(c["macro"], 0.55)} !important;
            background: linear-gradient(
                145deg,
                {hex_rgba(c["macro"], 0.16)} 0%,
                {hex_rgba(c["panel_raised"], 0.95)} 100%
            ) !important;
        }}

        div[data-testid="column"]:has(.episode-jump-rates) .stButton > button {{
            border-color: {hex_rgba(c["disclosure"], 0.55)} !important;
            background: linear-gradient(
                145deg,
                {hex_rgba(c["disclosure"], 0.16)} 0%,
                {hex_rgba(c["panel_raised"], 0.95)} 100%
            ) !important;
        }}

        div[data-testid="column"]:has(.episode-jump-active) .stButton > button {{
            border-color: {c["interactive"]} !important;
            box-shadow: 0 0 0 1px {hex_rgba(c["interactive"], 0.35)},
                        0 6px 20px {hex_rgba(c["interactive"], 0.2)} !important;
            color: {c["interactive"]} !important;
        }}

        div[data-testid="column"]:has(.episode-jump-active) .stButton > button p {{
            color: {c["interactive"]} !important;
        }}

        div[data-testid="column"]:has(.episode-jump-marker) .stButton > button:hover {{
            transform: translateY(-2px);
            border-color: {c["interactive"]} !important;
            color: {c["interactive"]} !important;
        }}

        div[data-testid="column"]:has(.episode-jump-marker) .stButton > button:hover p {{
            color: {c["interactive"]} !important;
        }}

        .episode-pills-host + div [role="radiogroup"],
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] {{
            gap: 0.55rem !important;
            flex-wrap: wrap !important;
        }}

        .episode-pills-host + div [role="radiogroup"] button,
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] button,
        [data-baseweb="button-group"] button {{
            background: {hex_rgba(c["panel_raised"], 0.95)} !important;
            color: {c["paper"]} !important;
            border: 1px solid {c["border"]} !important;
            border-radius: 999px !important;
            padding: 0.45rem 1rem !important;
            font-weight: 700 !important;
            font-size: 0.88rem !important;
            transition: all 0.2s ease !important;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18) !important;
        }}

        .episode-pills-host + div [role="radiogroup"] button p,
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] button p,
        [data-baseweb="button-group"] button p {{
            color: {c["paper"]} !important;
            font-weight: 700 !important;
        }}

        .episode-pills-host + div [role="radiogroup"] button[aria-checked="true"],
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] button[aria-checked="true"],
        [data-baseweb="button-group"] button[aria-checked="true"] {{
            background: linear-gradient(
                135deg,
                {hex_rgba(c["interactive"], 0.95)} 0%,
                {hex_rgba(c["disclosure"], 0.85)} 100%
            ) !important;
            color: {c["ink"]} !important;
            border-color: {c["interactive"]} !important;
            box-shadow: 0 0 18px {hex_rgba(c["interactive"], 0.35)} !important;
        }}

        .episode-pills-host + div [role="radiogroup"] button[aria-checked="true"] p,
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] button[aria-checked="true"] p,
        [data-baseweb="button-group"] button[aria-checked="true"] p {{
            color: {c["ink"]} !important;
        }}

        .episode-pills-host + div [role="radiogroup"] button:hover,
        div[data-testid="stHorizontalBlock"] [role="radiogroup"] button:hover {{
            border-color: {c["interactive"]} !important;
            transform: translateY(-1px);
        }}

        .episode-jump-marker {{
            display: none;
        }}

        .episode-jump-grid {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.85rem;
            margin-top: 0.65rem;
        }}

        .episode-jump-grid .episode-jump-card {{
            margin-top: 0;
            height: 100%;
        }}

        .episode-jump-card {{
            margin-top: 0.65rem;
            padding: 0.7rem 0.8rem;
            border-radius: 12px;
            border: 1px solid {c["border_subtle"]};
            background: {hex_rgba(c["ink"], 0.35)};
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }}

        .episode-jump-card-active {{
            border-color: {hex_rgba(c["interactive"], 0.55)} !important;
            box-shadow: 0 0 20px {hex_rgba(c["interactive"], 0.18)};
        }}

        .episode-jump-card-gfc {{
            border-color: {hex_rgba(c["alarm"], 0.3)};
            background: linear-gradient(145deg, {hex_rgba(c["alarm"], 0.1)} 0%, {hex_rgba(c["ink"], 0.35)} 100%);
        }}

        .episode-jump-card-covid {{
            border-color: {hex_rgba(c["macro"], 0.3)};
            background: linear-gradient(145deg, {hex_rgba(c["macro"], 0.1)} 0%, {hex_rgba(c["ink"], 0.35)} 100%);
        }}

        .episode-jump-card-rates {{
            border-color: {hex_rgba(c["disclosure"], 0.3)};
            background: linear-gradient(145deg, {hex_rgba(c["disclosure"], 0.1)} 0%, {hex_rgba(c["ink"], 0.35)} 100%);
        }}

        .episode-jump-tag {{
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {c["interactive"]};
            margin-bottom: 0.3rem;
        }}

        .episode-jump-blurb {{
            font-size: 0.82rem;
            line-height: 1.45;
            color: {c["muted"]};
            margin: 0;
        }}

        .episode-shock-card {{
            border-radius: 14px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.85rem;
            border: 1px solid {c["border_subtle"]};
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }}

        .episode-shock-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.2);
        }}

        .episode-shock-gfc {{
            background: linear-gradient(145deg, {hex_rgba(c["alarm"], 0.14)} 0%, {hex_rgba(c["panel_raised"], 0.92)} 100%);
            border-color: {hex_rgba(c["alarm"], 0.35)};
        }}

        .episode-shock-covid {{
            background: linear-gradient(145deg, {hex_rgba(c["macro"], 0.12)} 0%, {hex_rgba(c["panel_raised"], 0.92)} 100%);
            border-color: {hex_rgba(c["macro"], 0.35)};
        }}

        .episode-shock-rates {{
            background: linear-gradient(145deg, {hex_rgba(c["disclosure"], 0.12)} 0%, {hex_rgba(c["panel_raised"], 0.92)} 100%);
            border-color: {hex_rgba(c["disclosure"], 0.35)};
        }}

        .episode-card-top {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.55rem;
            margin-bottom: 0.75rem;
        }}

        .episode-pill {{
            font-family: '{f["mono"]}', monospace;
            font-weight: 700;
            font-size: 0.9rem;
            color: {c["paper"]};
            padding: 0.2rem 0.55rem;
            border-radius: 8px;
            background: {hex_rgba(c["ink"], 0.5)};
            border: 1px solid {c["border"]};
        }}

        .episode-tag {{
            font-size: 0.76rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {c["interactive"]};
        }}

        .episode-stat-grid {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.65rem;
            margin-bottom: 0.75rem;
        }}

        .episode-stat {{
            padding: 0.55rem 0.65rem;
            border-radius: 10px;
            background: {hex_rgba(c["ink"], 0.4)};
            border: 1px solid {c["border_subtle"]};
        }}

        .episode-stat-label {{
            display: block;
            font-size: 0.68rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {c["muted"]};
            margin-bottom: 0.25rem;
        }}

        .episode-stat-value {{
            font-size: 0.88rem;
            color: {c["paper"]};
            line-height: 1.35;
        }}

        .episode-human {{
            font-size: 0.9rem;
            line-height: 1.55;
            color: {c["paper"]};
            margin: 0;
            padding-top: 0.15rem;
            border-top: 1px solid {hex_rgba(c["border"], 0.65)};
        }}

        .lens-band {{
            height: 3px;
            border-radius: 999px;
            margin: 0.15rem 0 0.75rem 0;
            width: 100%;
        }}

        .lens-title-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            min-height: 2.35rem;
            margin-bottom: 0.15rem;
        }}

        .lens-title-spacer {{
            flex: 0 0 40%;
            max-width: 9rem;
            min-width: 6.5rem;
            height: 1px;
        }}

        .lens-head-title {{
            margin-bottom: 0 !important;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) {{
            flex-wrap: nowrap !important;
            align-items: center !important;
            margin-bottom: 0.15rem;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) > div[data-testid="column"] {{
            flex: 1 1 auto !important;
            width: auto !important;
            max-width: none !important;
            min-height: 2.35rem;
            display: flex;
            align-items: center;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) > div[data-testid="column"]:last-child {{
            flex: 0 1 40% !important;
            min-width: 6.5rem !important;
            max-width: 9rem !important;
            justify-content: flex-end;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton {{
            width: 100%;
            margin: 0;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button[kind="secondary"],
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button[kind="primary"],
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"],
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-primary"] {{
            width: 100% !important;
            margin: 0 !important;
            padding: 0.4rem 0.6rem !important;
            font-size: 0.76rem !important;
            line-height: 1.2 !important;
            white-space: normal !important;
            text-align: center !important;
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            min-height: 2.1rem;
            box-sizing: border-box !important;
            background: {hex_rgba(c["ink"], 0.9)} !important;
            color: {c["interactive"]} !important;
            border: 1px solid {hex_rgba(c["interactive"], 0.5)} !important;
            border-radius: 10px !important;
            box-shadow: none !important;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button span,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"] p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"] span {{
            white-space: normal !important;
            line-height: 1.2 !important;
            text-align: center !important;
            width: 100%;
            color: {c["interactive"]} !important;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button:hover,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"]:hover {{
            background: {interactive_bg} !important;
            border-color: {c["interactive"]} !important;
            color: {c["paper"]} !important;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button:hover p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button:hover span,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"]:hover p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"]:hover span {{
            color: {c["paper"]} !important;
        }}

        .capped-note {{
            margin: 0.35rem 0 0.5rem;
            font-size: 0.82rem;
        }}

        .lens-band-macro {{
            background: linear-gradient(90deg, {c["macro"]} 0%, transparent 100%);
        }}

        .lens-band-disclosure {{
            background: linear-gradient(90deg, {c["disclosure"]} 0%, transparent 100%);
        }}

        .chart-caption {{
            margin-top: -0.15rem;
            margin-bottom: 0.65rem;
            font-size: 0.9rem;
            line-height: 1.45;
            padding: 0.55rem 0.75rem;
            border-radius: 10px;
            border: 1px solid {c["border_subtle"]};
        }}

        .chart-heading {{
            font-family: '{f["heading"]}', sans-serif;
            font-size: 0.95rem;
            font-weight: 600;
            color: {c["paper"]};
            margin: 0 0 0.4rem;
            letter-spacing: 0.01em;
        }}

        .validation-verdict {{
            display: inline-block;
            font-family: '{f["mono"]}', monospace;
            font-size: 0.78rem;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            color: {c["interactive"]};
            border: 1px solid {hex_rgba(c["interactive"], 0.45)};
            background: {hex_rgba(c["interactive"], 0.08)};
            border-radius: 999px;
            padding: 0.25rem 0.7rem;
            margin-bottom: 0.75rem;
        }}

        .validation-table-wrap {{
            overflow-x: auto;
            margin-top: 0.5rem;
        }}

        .validation-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.88rem;
        }}

        .validation-table th,
        .validation-table td {{
            text-align: left;
            padding: 0.45rem 0.55rem;
            border-bottom: 1px solid {c["border_subtle"]};
        }}

        .validation-table th {{
            color: {c["muted"]};
            font-weight: 500;
        }}

        .macro-caption {{
            color: {c["macro"]};
            background: {macro_bg};
            border-color: {hex_rgba(c["macro"], 0.22)};
        }}

        .disclosure-caption {{
            color: {c["disclosure"]};
            background: {disclosure_bg};
            border-color: {hex_rgba(c["disclosure"], 0.22)};
        }}

        .contrib-plain, .gap-plain {{
            margin: 0.35rem 0 0.75rem;
            font-size: 0.92rem;
            line-height: 1.45;
            color: {c["muted"]};
        }}

        .episode-note {{
            font-size: 0.82rem;
            margin: -0.15rem 0 0.65rem 0;
            padding-left: 0.15rem;
            line-height: 1.4;
        }}

        .data-health {{
            background: {c["panel"]};
            border: 1px solid {c["border_subtle"]};
            border-radius: 12px;
            padding: 0.65rem 0.9rem;
            margin-bottom: 0.85rem;
            line-height: 1.45;
        }}

        .gap-readout {{
            margin: 0.35rem 0 0.5rem;
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem;
            align-items: baseline;
        }}

        .gap-label {{
            font-weight: 600;
            color: {c["paper"]};
        }}

        .rotation-story {{
            margin-top: 0.15rem;
            margin-bottom: 0.55rem;
            color: {c["paper"]};
        }}

        .accent-hint {{
            color: {c["interactive"]};
            font-size: 0.92rem;
            margin-bottom: 0.65rem;
        }}

        .accent-pill {{
            border-color: {c["interactive"]} !important;
            color: {c["interactive"]} !important;
            background: {interactive_bg} !important;
        }}

        .episode-head {{
            font-size: 0.76rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 0.35rem;
            cursor: help;
            text-decoration: underline dotted {hex_rgba(c["muted"], 0.85)};
            text-underline-offset: 0.22rem;
            color: {c["muted"]};
        }}

        .episode-head:hover {{
            color: {c["interactive"]} !important;
        }}

        .episode-cell {{
            font-size: 0.88rem;
            padding: 0.5rem 0;
            border-bottom: 1px solid {c["border_subtle"]};
            color: {c["paper"]};
        }}

        .episode-cell .mono {{
            color: {c["paper"]};
        }}

        div[data-testid="stSlider"] label {{
            color: {c["interactive"]} !important;
            font-weight: 600;
            font-size: 0.95rem !important;
        }}

        div[data-testid="stSlider"] [data-baseweb="slider"] > div > div {{
            background: {c["chart_muted"]} !important;
        }}

        div[data-testid="stSlider"] [role="slider"] {{
            background: {c["interactive"]} !important;
            border: 2px solid {c["ink"]} !important;
            box-shadow: 0 0 0 1px {interactive_border};
        }}

        .panel-subtitle {{
            margin-top: -0.15rem;
            margin-bottom: 0.65rem;
        }}

        .how-to-read {{
            background: {c["panel"]};
            border: 1px solid {c["border"]};
            border-radius: 12px;
            padding: 0.9rem 1rem;
            margin-bottom: 1rem;
        }}

        .how-to-read p {{
            margin: 0.35rem 0;
            font-size: 0.9rem;
        }}

        .metric-grid {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 0.65rem;
            margin-top: 0.75rem;
        }}

        .metric-grid .metric-tile {{
            margin-top: 0;
        }}

        .metric-tile {{
            background: {c["ink"]};
            border-radius: 12px;
            padding: 0.75rem 0.9rem;
            border: 1px solid {c["border_subtle"]};
            margin-top: 0.75rem;
            transition: border-color 0.15s ease, background 0.15s ease;
        }}

        .metric-tile:hover {{
            border-color: {hex_rgba(c["macro"], 0.45)};
            background: {macro_bg};
        }}

        .metric-tile .label {{
            color: {c["muted"]};
            font-size: 0.76rem;
            margin-bottom: 0.2rem;
        }}

        .metric-tile .value {{
            font-family: '{f["mono"]}', monospace;
            font-size: 1.02rem;
            color: {c["paper"]};
        }}

        .stress-bar-track {{
            height: 10px;
            border-radius: 999px;
            background: {c["ink"]};
            margin: 0.85rem 0 0.35rem;
            overflow: hidden;
            border: 1px solid {c["border_subtle"]};
        }}

        .stress-bar-fill {{
            height: 100%;
            border-radius: 999px;
            box-shadow: 0 0 12px {hex_rgba(c["alarm"], 0.35)};
        }}

        .focus-active-label {{
            margin: 0 0 0.35rem 0;
            font-size: 0.84rem;
            color: {c["interactive"]};
        }}

        .focus-active-inline {{
            margin: 0 0 0.2rem 0;
            min-height: 0;
        }}

        .anxiety-spark {{
            display: flex;
            justify-content: flex-end;
        }}

        .anxiety-panel-wrap {{
            position: relative;
        }}

        .anxiety-panel-glow {{
            position: absolute;
            top: -2rem;
            right: 0;
            width: 8rem;
            height: 8rem;
            pointer-events: none;
            opacity: 0.35;
            background:
                radial-gradient(circle at 30% 40%, {hex_rgba(c["interactive"], 0.2)} 0%, transparent 55%),
                radial-gradient(circle at 70% 60%, {hex_rgba(c["macro"], 0.15)} 0%, transparent 50%);
            animation: financeGlow 8s ease-in-out infinite alternate;
        }}

        @keyframes financeGlow {{
            from {{ transform: translateY(0) scale(1); opacity: 0.28; }}
            to {{ transform: translateY(-6px) scale(1.05); opacity: 0.42; }}
        }}

        @keyframes sparkDraw {{
            from {{ stroke-dashoffset: 120; opacity: 0.35; }}
            to {{ stroke-dashoffset: 0; opacity: 1; }}
        }}

        .sparkline-line {{
            fill: none;
        }}

        .sparkline-animate {{
            stroke-dasharray: 120;
            stroke-dashoffset: 120;
            animation: sparkDraw 1.1s ease forwards;
        }}

        .sparkline-live-dot {{
            animation: sparkPulse 1.6s ease-in-out infinite;
        }}

        @keyframes sparkPulse {{
            0%, 100% {{ opacity: 1; r: 2.4; }}
            50% {{ opacity: 0.55; }}
        }}

        .anxiety-title-row {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.55rem 0.75rem;
            margin-bottom: 0.15rem;
        }}

        .tracking-badge {{
            display: inline-block;
            font-size: 0.72rem;
            letter-spacing: 0.04em;
            color: {c["interactive"]};
            border: 1px solid {hex_rgba(c["interactive"], 0.45)};
            background: {hex_rgba(c["interactive"], 0.08)};
            border-radius: 999px;
            padding: 0.2rem 0.65rem;
        }}

        .anxiety-head-row {{
            display: grid;
            grid-template-columns: 2rem 1.4fr 5.5rem 5.25rem 4rem;
            gap: 0.65rem;
            align-items: center;
            font-size: 0.68rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 0 0.85rem 0.35rem;
            margin-top: 0.5rem;
        }}

        .anxiety-card {{
            display: grid;
            grid-template-columns: 2rem 1.4fr 5.5rem 5.25rem 4rem;
            gap: 0.65rem;
            align-items: center;
            padding: 0.7rem 0.85rem;
            margin-bottom: 0;
            border-radius: 12px 12px 0 0;
            border: 1px solid {c["border_subtle"]};
            border-bottom: none;
            background: {hex_rgba(c["panel_raised"], 0.75)};
            transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
        }}

        .anxiety-action-anchor {{
            display: none;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-card) {{
            margin-bottom: 0 !important;
            padding-bottom: 0 !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor) {{
            display: none !important;
            height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: hidden !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] {{
            margin-top: 0 !important;
            margin-bottom: 0.7rem !important;
            padding-top: 0 !important;
            padding-left: 0 !important;
            padding-right: 0 !important;
            width: 100% !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton {{
            width: 100%;
            margin: 0;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button[kind="secondary"],
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button[kind="primary"] {{
            width: 100% !important;
            margin: 0 !important;
            border-radius: 0 0 12px 12px !important;
            border: 1px solid {c["border_subtle"]} !important;
            border-top: 1px dashed {hex_rgba(c["border"], 0.85)} !important;
            background: {hex_rgba(c["ink"], 0.72)} !important;
            color: {c["muted"]} !important;
            font-size: 0.78rem !important;
            font-weight: 600 !important;
            padding: 0.42rem 0.85rem !important;
            box-shadow: none !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button p,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button span,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button div {{
            color: {c["muted"]} !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button:hover,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button:hover[kind="secondary"] {{
            color: {c["interactive"]} !important;
            border-color: {hex_rgba(c["interactive"], 0.5)} !important;
            background: {hex_rgba(c["interactive"], 0.1)} !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button:hover p,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button:hover span {{
            color: {c["interactive"]} !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"]:has(.anxiety-row-footer) {{
            margin-top: 0 !important;
            margin-bottom: 0.7rem !important;
            padding-top: 0 !important;
            padding-left: 0 !important;
            padding-right: 0 !important;
            width: 100% !important;
        }}

        .anxiety-row-footer {{
            width: 100%;
            box-sizing: border-box;
            margin: 0;
            border-radius: 0 0 12px 12px;
            border: 1px solid {c["border_subtle"]};
            border-top: 1px dashed {hex_rgba(c["border"], 0.85)};
            background: {hex_rgba(c["ink"], 0.72)};
            color: {c["muted"]};
            font-size: 0.78rem;
            font-weight: 600;
            line-height: 1.35;
            text-align: center;
            padding: 0.42rem 0.85rem;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-card):hover .anxiety-card {{
            border-color: {hex_rgba(c["border"], 0.9)};
        }}

        .anxiety-rank {{
            font-size: 0.82rem;
            color: {c["muted"]};
            text-align: center;
        }}

        .anxiety-theme {{
            font-size: 0.9rem;
            font-weight: 600;
            color: {c["paper"]};
            line-height: 1.3;
        }}

        .anxiety-spark-wrap {{
            display: flex;
            justify-content: center;
            align-items: center;
        }}

        .anxiety-metric {{
            display: flex;
            flex-direction: column;
            align-items: flex-end;
            justify-content: center;
            gap: 0.08rem;
            white-space: nowrap;
            font-family: '{f["mono"]}', monospace;
        }}

        .anxiety-share-metric {{
            flex-direction: row;
            align-items: baseline;
            gap: 0.15rem;
        }}

        .anxiety-change-track {{
            font-size: 0.62rem;
            line-height: 1.1;
            font-weight: 500;
        }}

        .anxiety-metric-val {{
            font-size: 0.92rem;
            font-weight: 600;
        }}

        .anxiety-metric-unit {{
            font-size: 0.72rem;
            color: {c["muted"]};
            font-weight: 500;
        }}

        .anxiety-delta-up .anxiety-metric-val {{
            color: {c["alarm"]};
        }}

        .anxiety-delta-down .anxiety-metric-val {{
            color: {c["macro"]};
        }}

        .anxiety-delta-flat .anxiety-metric-val {{
            color: {c["muted"]};
        }}

        .anxiety-share-metric .anxiety-metric-val {{
            color: {c["paper"]};
        }}

        .sparkline {{
            display: block;
        }}

        .contrib-wrap {{
            margin: -0.35rem 0 0.25rem 0;
            padding: 0 0 0.85rem;
        }}

        .verdict-score {{
            font-size: 3.2rem;
        }}

        .contrib-bar {{
            display: flex;
            height: 10px;
            border-radius: 999px;
            overflow: hidden;
            background: {c["ink"]};
            border: 1px solid {c["border_subtle"]};
            margin-bottom: 0.45rem;
        }}

        .contrib-seg {{
            height: 100%;
        }}

        .contrib-seg-up {{
            background: {c["alarm"]};
        }}

        .contrib-seg-down {{
            background: {c["macro"]};
        }}

        .contrib-legend {{
            font-size: 0.82rem;
            line-height: 1.35;
        }}

        .contrib-legend .heat-tag {{
            color: {c["alarm"]};
            font-weight: 600;
        }}

        .contrib-legend .cool-tag {{
            color: {c["macro"]};
            font-weight: 600;
        }}

        .lag-pill {{
            display: inline-block;
            background: {interactive_bg};
            border: 1px solid {interactive_border};
            border-radius: 999px;
            padding: 0.2rem 0.65rem;
            font-family: '{f["mono"]}', monospace;
            font-size: 0.82rem;
        }}

        div[data-testid="stPlotlyChart"] {{
            background: {c["panel_raised"]};
            border: 1px solid {c["border_subtle"]};
            border-radius: 12px;
            padding: 0.35rem;
            overflow: visible;
            width: 100% !important;
            max-width: 100%;
            min-width: 0;
        }}

        div[data-testid="stPlotlyChart"] > div,
        div[data-testid="stPlotlyChart"] .js-plotly-plot,
        div[data-testid="stPlotlyChart"] .plot-container.plotly,
        div[data-testid="stPlotlyChart"] iframe {{
            width: 100% !important;
            max-width: 100% !important;
        }}

        [data-testid="stVerticalBlockBorderWrapper"] {{
            background: {c["panel"]};
            border-color: {c["border"]} !important;
            border-radius: 14px;
            padding: 0.85rem 0.95rem;
            width: 100% !important;
            box-sizing: border-box;
        }}

        .stSelectbox label, .stMarkdown, .stMarkdown p {{
            color: {c["paper"]} !important;
        }}

        div[data-baseweb="select"] > div {{
            background-color: {c["ink"]} !important;
            color: {c["paper"]} !important;
            border-color: {c["border"]} !important;
        }}

        div[data-baseweb="select"] > div:hover {{
            border-color: {hex_rgba(c["interactive"], 0.55)} !important;
        }}

        .stButton > button,
        .stButton > button[kind="secondary"],
        .stButton > button[kind="primary"] {{
            background: {c["panel_raised"]} !important;
            color: {c["paper"]} !important;
            border: 1px solid {c["border"]} !important;
            border-radius: 10px;
            padding: 0.42rem 0.9rem;
            font-weight: 600;
            transition: all 0.15s ease;
        }}

        .stButton > button p,
        .stButton > button span,
        .stButton > button div {{
            color: {c["paper"]} !important;
        }}

        .stButton > button:hover,
        .stButton > button:hover[kind="secondary"] {{
            border-color: {c["interactive"]} !important;
            color: {c["interactive"]} !important;
            background: {interactive_bg} !important;
        }}

        .stButton > button:hover p,
        .stButton > button:hover span {{
            color: {c["interactive"]} !important;
        }}

        .stButton > button:focus {{
            border-color: {c["interactive"]} !important;
            box-shadow: 0 0 0 2px {hex_rgba(c["interactive"], 0.25)};
        }}

        /* Clear focus sits after global button skin */
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"] {{
            background: {hex_rgba(c["ink"], 0.9)} !important;
            color: {c["interactive"]} !important;
            border-color: {hex_rgba(c["interactive"], 0.5)} !important;
        }}

        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) .stButton > button span,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"] p,
        div[data-testid="stHorizontalBlock"]:has(.lens-head-title) [data-testid="stBaseButton-secondary"] span {{
            color: {c["interactive"]} !important;
        }}

        /* Anxiety chart buttons: must follow global .stButton rules */
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button[kind="secondary"],
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button[kind="primary"],
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] [data-testid="stBaseButton-secondary"],
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] [data-testid="stBaseButton-primary"] {{
            width: 100% !important;
            margin: 0 !important;
            border-radius: 0 0 12px 12px !important;
            border: 1px solid {c["border_subtle"]} !important;
            border-top: 1px dashed {hex_rgba(c["border"], 0.85)} !important;
            background: {hex_rgba(c["ink"], 0.72)} !important;
            color: {c["muted"]} !important;
            font-size: 0.78rem !important;
            font-weight: 600 !important;
            padding: 0.42rem 0.85rem !important;
            box-shadow: none !important;
        }}

        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button p,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] .stButton > button span,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] [data-testid="stBaseButton-secondary"] p,
        div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
        + div[data-testid="stElementContainer"] [data-testid="stBaseButton-secondary"] span {{
            color: {c["muted"]} !important;
        }}

        [data-testid="stVerticalBlockBorderWrapper"] div[data-testid="stElementContainer"] {{
            padding-left: 0;
            padding-right: 0;
        }}

        label[data-baseweb="checkbox"] span {{
            color: {c["muted"]} !important;
        }}

        label[data-baseweb="checkbox"]:hover span {{
            color: {c["paper"]} !important;
        }}

        .stCheckbox {{
            display: flex;
            justify-content: flex-end;
        }}

        .color-legend {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.85rem 1.25rem;
            align-items: center;
            margin: 0 0 0.9rem 0;
            font-size: 0.8rem;
        }}

        .legend-item {{
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
        }}

        .legend-swatch {{
            width: 0.65rem;
            height: 0.65rem;
            border-radius: 999px;
            display: inline-block;
        }}

        .legend-macro {{
            background: {c["macro"]};
            box-shadow: 0 0 8px {hex_rgba(c["macro"], 0.45)};
        }}

        .legend-disclosure {{
            background: {c["disclosure"]};
            box-shadow: 0 0 8px {hex_rgba(c["disclosure"], 0.35)};
        }}

        .legend-interactive {{
            background: {c["interactive"]};
            box-shadow: 0 0 8px {hex_rgba(c["interactive"], 0.35)};
        }}

        .legend-stress {{
            background: linear-gradient(90deg, {c["calm"]}, {c["alarm"]});
        }}

        @media (max-width: 1280px) {{
            .block-container {{
                max-width: 100%;
            }}

            section.main div[data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
            }}

            section.main div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
                flex: 1 1 100% !important;
                width: 100% !important;
                max-width: 100% !important;
            }}

            .episode-jump-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}

            .lens-title-spacer {{
                display: none;
            }}

            div[data-testid="stHorizontalBlock"]:has(.lens-head-title) {{
                flex-wrap: nowrap !important;
            }}

            div[data-testid="stHorizontalBlock"]:has(.lens-head-title) > div[data-testid="column"] {{
                flex: 1 1 auto !important;
                width: auto !important;
                max-width: none !important;
            }}

            div[data-testid="stHorizontalBlock"]:has(.lens-head-title) > div[data-testid="column"]:last-child {{
                flex: 0 1 40% !important;
                min-width: 5.75rem !important;
                max-width: 9rem !important;
            }}
        }}

        @media (max-width: 960px) {{
            .block-container {{
                max-width: 100%;
                padding-left: 1rem;
                padding-right: 1rem;
            }}

            .hero-question {{
                font-size: 1.4rem;
            }}

            .episode-jump-grid {{
                grid-template-columns: 1fr;
            }}

            .metric-grid {{
                grid-template-columns: 1fr;
            }}

            .episode-stat-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}

            .anxiety-head-row {{
                display: none;
            }}

            .anxiety-card {{
                grid-template-columns: 1.75rem 1fr auto;
                grid-template-areas:
                    "rank theme theme"
                    "rank spark delta"
                    ". . share";
                row-gap: 0.35rem;
                border-radius: 12px 12px 0 0;
            }}

            div[data-testid="stElementContainer"]:has(.anxiety-action-anchor)
            + div[data-testid="stElementContainer"] .stButton > button {{
                font-size: 0.76rem !important;
            }}

            .anxiety-rank {{ grid-area: rank; }}
            .anxiety-theme {{ grid-area: theme; }}
            .anxiety-spark-wrap {{ grid-area: spark; justify-content: flex-start; }}
            .anxiety-metric:not(.anxiety-share-metric) {{ grid-area: delta; }}
            .anxiety-share-metric {{ grid-area: share; }}

            div[data-testid="column"] {{
                min-width: 0;
            }}
        }}

        @media (max-width: 640px) {{
            .brand-title {{
                font-size: 1.3rem;
            }}

            .color-legend {{
                gap: 0.55rem 0.85rem;
            }}

            .episode-stat-grid {{
                grid-template-columns: 1fr;
            }}

            .verdict-strip {{
                padding: 1.1rem 1.15rem;
            }}

            .verdict-score {{
                font-size: 2.35rem !important;
            }}

            .contrib-wrap {{
                padding: 0 0 0.85rem;
            }}

            .section-heading {{
                font-size: 1.05rem;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
