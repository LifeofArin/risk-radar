"""Derived readouts for the Risk Radar dashboard."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import config
from leadlag import best_lag, cross_correlation_by_lag, describe_lead_lag, quarters_phrase


def _theme_label(raw: str) -> str:
    return config.theme_display_name(str(raw))


def _stress_at(macro: pd.DataFrame, as_of: pd.Timestamp) -> float | None:
    frame = macro.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    row = frame.loc[frame["quarter"] == as_of]
    if row.empty:
        row = frame.loc[frame["quarter"] <= as_of].sort_values("quarter").tail(1)
    if row.empty:
        return None
    return float(row.iloc[-1]["stress_score"])


def _share_at(disclosure: pd.DataFrame, theme: str, as_of: pd.Timestamp) -> float | None:
    frame = disclosure.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    row = frame.loc[(frame["theme"] == theme) & (frame["quarter"] == as_of)]
    if row.empty:
        return None
    return float(row.iloc[-1]["share_pct"])


def _stress_tone(score: float) -> str:
    if score < 34:
        return "relatively calm"
    if score < 67:
        return "uneasy"
    return "high"


def _quarter_label(as_of: pd.Timestamp) -> str:
    ts = pd.Timestamp(as_of)
    return f"{ts.year} Q{ts.quarter}"


def macro_series_trend(
    fred: pd.DataFrame,
    series_id: str,
    as_of: pd.Timestamp,
    lookback: int | None = None,
) -> str | None:
    """Plain phrase for one macro input vs a few quarters ago."""
    lookback = lookback or config.MACRO_TREND_LOOKBACK_QUARTERS
    frame = fred.loc[fred["series_id"] == series_id].copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.loc[frame["date"] <= as_of].sort_values("date")
    if len(frame) <= lookback:
        return None

    latest = float(frame.iloc[-1]["value"])
    prior = float(frame.iloc[-1 - lookback]["value"])
    label = config.LAYMAN_MACRO_LABELS.get(
        series_id,
        config.FRED_SERIES.get(series_id, series_id),
    )
    span = quarters_phrase(lookback)

    if prior == 0:
        return None
    pct_chg = 100.0 * (latest - prior) / abs(prior)
    if abs(pct_chg) < config.MACRO_TREND_FLAT_PCT:
        return f"{label} is about flat vs {span} ago"

    if pct_chg > 0:
        return f"{label} is up vs {span} ago"
    return f"{label} is down vs {span} ago"


def macro_pulse(fred: pd.DataFrame, as_of: pd.Timestamp) -> str:
    """Short macro trend sentence for the as-of quarter."""
    phrases = []
    for series_id in config.STRESS_MACRO_SERIES:
        phrase = macro_series_trend(fred, series_id, as_of)
        if phrase:
            phrases.append(phrase)
    if not phrases:
        return "Not enough macro history to describe a trend at this quarter."
    if len(phrases) == 1:
        return phrases[0].capitalize() + "."
    return phrases[0].capitalize() + ", and " + ", ".join(phrases[1:]) + "."


def human_macro_caption(fred: pd.DataFrame, as_of: pd.Timestamp) -> str:
    """Real-life framing for the macro lens caption."""
    pulse = macro_pulse(fred, as_of)
    if "Not enough" in pulse:
        return pulse
    return (
        f"In everyday terms: {pulse.rstrip('.')}. "
        "That is what households and businesses were feeling in the data at the time."
    )


def disclosure_pulse(disclosure: pd.DataFrame, as_of: pd.Timestamp) -> str:
    """Short filing-language sentence for the as-of quarter."""
    top_theme, top_share = _top_core_theme(disclosure, as_of)
    if top_theme is None or top_share is None:
        return "No core theme filing data at this quarter."

    recession = _share_at(disclosure, "Recession", as_of)
    inflation = _share_at(disclosure, "Inflation", as_of)
    parts = [
        f"{top_theme} shows up most often in filings ({top_share:.1f}% of reports that quarter)."
    ]
    if recession is not None:
        parts.append(f"Recession talk is at {recession:.1f}%.")
    if inflation is not None and inflation != recession:
        parts.append(f"Inflation talk is at {inflation:.1f}%.")
    return " ".join(parts)


def human_disclosure_caption(disclosure: pd.DataFrame, as_of: pd.Timestamp) -> str:
    """Real-life framing for the filing lens caption."""
    pulse = disclosure_pulse(disclosure, as_of)
    if "No core" in pulse:
        return pulse
    return (
        f"If you read quarterly reports from that season: {pulse.rstrip('.')}. "
        "That is the language CEOs and CFOs put in writing, not news headlines."
    )


def gap_plain_sentence(gap: dict) -> str:
    """Layman read on stress score vs filing share."""
    stress = gap.get("stress")
    share = gap.get("share")
    theme = _theme_label(gap.get("theme", config.STRESS_LANGUAGE_GAP_THEME))
    gap_value = gap.get("gap")
    if stress is None or share is None or gap_value is None:
        return gap.get("label", "Not enough data to compare stress and filing language.")

    if gap_value >= config.STRESS_LANGUAGE_GAP_WIDE:
        return (
            f"The spreadsheets look worse than the annual reports sound. "
            f"Stress reads {stress:.0f} while only {share:.1f}% of filings mention {theme}."
        )
    if gap_value <= -config.STRESS_LANGUAGE_GAP_WIDE:
        return (
            f"Companies are talking about {theme} ({share:.1f}% of filings) "
            f"more than the headline gauges suggest (stress {stress:.0f}). "
            "Boardrooms may be worried before the charts fully catch up."
        )
    return (
        f"What the numbers say (stress {stress:.0f}) and what filings say "
        f"({theme} at {share:.1f}%) are roughly telling the same story."
    )


def contributions_plain(contributions: pd.DataFrame) -> str:
    """Plain words for what is pushing the stress score up or down."""
    if contributions.empty:
        return "No contributor breakdown at this quarter."

    up = contributions.loc[contributions["z"] > 0].sort_values("z", ascending=False)
    down = contributions.loc[contributions["z"] < 0].sort_values("z")

    parts = []
    if not up.empty:
        names = ", ".join(str(x) for x in up["label"].head(2))
        parts.append(f"heating up the mood: {names}")
    if not down.empty:
        names = ", ".join(str(x) for x in down["label"].head(2))
        parts.append(f"keeping a lid on stress: {names}")
    if not parts:
        return "The main gauges sit near their usual range for this point in history."
    if len(parts) == 1:
        return parts[0].capitalize() + "."
    return parts[0].capitalize() + ", while " + parts[1] + "."


def _human_stress_lead(quarter: str, stress_score: float) -> str:
    if stress_score >= 67:
        return (
            f"In {quarter}, this feels like a rough patch in real life. "
            f"Stress is {stress_score:.0f} out of 100, the kind of reading you often see "
            f"when jobs, credit, or prices are under pressure."
        )
    if stress_score >= 34:
        return (
            f"In {quarter}, the mood is uneasy but not panicked. "
            f"Stress sits at {stress_score:.0f} out of 100. Worth watching closely."
        )
    return (
        f"In {quarter}, the economy looks steadier on paper. "
        f"Stress is {stress_score:.0f} out of 100, closer to a normal stretch in the data."
    )


def live_snapshot(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    fred: pd.DataFrame,
    as_of: pd.Timestamp,
    stress_score: float,
    gap: dict,
    rotation: str,
    movers: pd.DataFrame,
    contributions: pd.DataFrame,
) -> dict:
    """Plain-language readout that updates with the quarter scrubber."""
    quarter = _quarter_label(as_of)
    lead = _human_stress_lead(quarter, stress_score)

    bullets = [
        gap_plain_sentence(gap),
        contributions_plain(contributions),
    ]
    if rotation and "Not enough" not in rotation:
        bullets.append(f"On the ground in filings: {rotation.rstrip('.')}.")

    if not movers.empty:
        top = movers.iloc[0]
        if top["share_change_pp"] >= 0:
            theme_label = _theme_label(top["theme"])
            bullets.append(
                f"The phrase catching fire in reports is {theme_label}, "
                f"up {abs(top['share_change_pp']):.1f} points vs "
                f"{quarters_phrase(config.ANXIETY_RANK_LOOKBACK_QUARTERS)} ago."
            )
        else:
            theme_label = _theme_label(top["theme"])
            bullets.append(
                f"Talk about {theme_label} is fading in filings, "
                f"down {abs(top['share_change_pp']):.1f} points vs "
                f"{quarters_phrase(config.ANXIETY_RANK_LOOKBACK_QUARTERS)} ago."
            )

    return {
        "lead": lead,
        "bullets": bullets,
        "macro_caption": human_macro_caption(fred, as_of),
        "disclosure_caption": human_disclosure_caption(disclosure, as_of),
    }


def episode_human_story(row: pd.Series) -> str:
    """Human story for one shock episode card."""
    meta = config.episode_by_label(str(row.get("episode", "")))
    stress = row.get("stress_score")
    top = row.get("top_theme")
    top_share = row.get("top_share_pct")
    rec = row.get("recession_share_pct")
    lag = row.get("best_lag_q")

    opener = ""
    if meta:
        opener = f"{meta['human_blurb']} "

    if pd.notna(stress) and top:
        opener += (
            f"On our dashboard, stress was {stress:.0f} and {top} dominated filing talk "
            f"({top_share:.1f}% of reports)."
        )
    elif pd.notna(stress):
        opener += f"Stress scored {stress:.0f} that quarter."

    if pd.notna(rec):
        opener += f" Only {rec:.1f}% of filings mentioned recession outright."

    if pd.notna(lag):
        lag_int = int(lag)
        if lag_int > 0:
            opener += (
                f" Looking back from that date, the economy's warning signs tended to show up "
                f"about {quarters_phrase(lag_int)} before companies said recession in print."
            )
        elif lag_int < 0:
            opener += (
                f" Looking back from that date, companies talked recession about "
                f"{quarters_phrase(abs(lag_int))} before the macro data fully reflected it."
            )
        else:
            opener += " Macro and recession talk moved in the same quarter on history to that point."

    return opener.strip() or "Snapshot for this shock quarter."


def episode_plain_note(row: pd.Series) -> str:
    """One plain sentence for a shock episode row."""
    return episode_human_story(row)


def stress_language_gap(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    as_of: pd.Timestamp,
    theme_name: str | None = None,
) -> dict:
    """
    Compare macro stress score to a core theme filing share at one quarter.

    Positive gap means the stress score sits above disclosure share on a 0 to 100 scale.
    """
    theme_name = theme_name or config.STRESS_LANGUAGE_GAP_THEME
    stress = _stress_at(macro, as_of)
    share = _share_at(disclosure, theme_name, as_of)
    if stress is None or share is None:
        return {
            "theme": theme_name,
            "stress": stress,
            "share": share,
            "gap": None,
            "label": "Not enough data for a gap read at this quarter.",
        }

    gap = stress - share
    if gap >= config.STRESS_LANGUAGE_GAP_WIDE:
        label = "Numbers run ahead of filing language."
    elif gap <= -config.STRESS_LANGUAGE_GAP_WIDE:
        label = "Filing language runs ahead of the stress score."
    else:
        label = "Numbers and filing language sit roughly aligned."

    return {
        "theme": theme_name,
        "stress": stress,
        "share": share,
        "gap": gap,
        "label": label,
    }


def rotation_story(
    disclosure: pd.DataFrame,
    movers: pd.DataFrame,
    as_of: pd.Timestamp,
) -> str:
    """Plain sentence on what is heating up, flat, or cooling at one quarter."""
    if movers.empty:
        return "Not enough watchlist history to describe a rotation at this quarter."

    rising = movers.loc[movers["share_change_pp"] > config.ROTATION_FLAT_PP]
    falling = movers.loc[movers["share_change_pp"] < -config.ROTATION_FLAT_PP]

    parts = []
    if not rising.empty:
        top = rising.iloc[0]
        parts.append(f"{_theme_label(top['theme'])} is heating up")

    for theme_name in config.ROTATION_ANCHOR_THEMES:
        share_chg = _anchor_change(disclosure, theme_name, as_of)
        if share_chg is None:
            continue
        if abs(share_chg) <= config.ROTATION_FLAT_PP:
            parts.append(f"{theme_name} talk is flat")
        elif share_chg > config.ROTATION_FLAT_PP:
            parts.append(f"{theme_name} talk is rising")
        else:
            parts.append(f"{theme_name} talk is cooling")

    if not falling.empty and len(parts) < 4:
        cool = falling.iloc[0]
        parts.append(f"{_theme_label(cool['theme'])} is fading")

    if not parts:
        return "No sharp watchlist rotation this quarter. Themes are moving together."

    if len(parts) == 1:
        return parts[0].capitalize() + "."
    return parts[0].capitalize() + ", " + ", ".join(parts[1:]) + "."


def _anchor_change(
    disclosure: pd.DataFrame,
    theme_name: str,
    as_of: pd.Timestamp,
) -> float | None:
    frame = disclosure.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    frame = frame.loc[frame["quarter"] <= as_of]
    part = frame.loc[frame["theme"] == theme_name].sort_values("quarter")
    lookback = config.ANXIETY_RANK_LOOKBACK_QUARTERS
    if len(part) <= lookback:
        return None
    latest = part.iloc[-1]
    prior = part.iloc[-1 - lookback]
    return float(latest["share_pct"] - prior["share_pct"])


def headline_findings(crossover_pairs: dict[str, dict]) -> str:
    """One sentence comparing the main crossover pairs on full history."""
    chunks = []
    for theme_name in config.crossover_theme_names():
        pair = crossover_pairs[theme_name]
        lag = pair["best_lag"]
        macro_id = pair["macro_id"]
        if lag is None:
            continue
        chunk = describe_lead_lag(theme_name, macro_id, lag, corr_table=pair.get("corr_by_lag"))
        chunks.append(chunk.rstrip("."))

    if not chunks:
        return "Not enough paired history to report lead and lag yet."

    if len(chunks) == 1:
        return chunks[0] + "."

    return f"{chunks[0]}. {chunks[1]}."


def crossover_confidence_note(
    paired_quarters: int,
    correlation: float,
    theme_name: str,
    distinguishable: bool | None = None,
) -> str:
    """Caveat line for the crossover panel."""
    notes = []
    if paired_quarters < config.CROSSOVER_MIN_PAIRED_QUARTERS:
        notes.append(
            f"Only <span class=\"mono\">{paired_quarters}</span> paired quarters here, "
            f"treat the fit as noisy."
        )
    if distinguishable is False:
        notes.append(
            "Peak lag is not clearly distinguishable from noise, treat it as a weak signal."
        )
    elif pd.isna(correlation) or abs(correlation) < config.CORRELATION_WEAK_THRESHOLD:
        notes.append("Correlation is weak at this quarter slice.")
    if theme_name == "Inflation":
        notes.append(config.INFLATION_SMALL_SAMPLE_NOTE)
    if not notes:
        return "Correlation uses only quarters through your as-of date."
    return " ".join(notes)


def build_episode_table(
    macro: pd.DataFrame,
    disclosure: pd.DataFrame,
    crossover_pairs: dict[str, dict],
) -> pd.DataFrame:
    """Rows for the fixed shock episode comparison table."""
    rows = []
    for episode in config.EPISODE_SNAPSHOTS:
        as_of = pd.Timestamp(episode["quarter"])
        stress = _stress_at(macro, as_of)
        top_theme, top_share = _top_core_theme(disclosure, as_of)
        recession_share = _share_at(disclosure, config.CROSSOVER_THEME_NAME, as_of)

        pair = crossover_pairs.get(config.CROSSOVER_THEME_NAME, {})
        paired = pair.get("paired", pd.DataFrame()).copy()
        lag = None
        corr = None
        if not paired.empty:
            paired["quarter"] = pd.to_datetime(paired["quarter"])
            sliced = paired.loc[paired["quarter"] <= as_of]
            if len(sliced) >= 3:
                table = cross_correlation_by_lag(sliced["share_pct"], sliced["macro_value"])
                peak = best_lag(table)
                lag = peak["lag"]
                corr = peak["correlation"]

        rows.append(
            {
                "episode": episode["label"],
                "note": episode.get("note", ""),
                "quarter": as_of,
                "stress_score": stress,
                "top_theme": top_theme,
                "top_share_pct": top_share,
                "recession_share_pct": recession_share,
                "best_lag_q": lag,
                "best_correlation": corr,
            }
        )
    return pd.DataFrame(rows)


def _top_core_theme(disclosure: pd.DataFrame, as_of: pd.Timestamp) -> tuple[str | None, float | None]:
    core = {item["name"] for item in config.CORE_THEMES}
    frame = disclosure.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    row = frame.loc[(frame["quarter"] == as_of) & (frame["theme"].isin(core))]
    if row.empty:
        return None, None
    best = row.sort_values("share_pct", ascending=False).iloc[0]
    return str(best["theme"]), float(best["share_pct"])


def data_health(disclosure: pd.DataFrame, as_of: pd.Timestamp) -> dict:
    """Cache and denominator health for the as-of quarter."""
    frame = disclosure.copy()
    frame["quarter"] = pd.to_datetime(frame["quarter"])
    row = frame.loc[frame["quarter"] == as_of]
    denominator = int(row.iloc[0]["denominator"]) if not row.empty else None
    capped = int(row.loc[row["hits_capped"] == True, "theme"].nunique()) if not row.empty else 0

    cache_paths = [
        Path(config.DATA_RAW_DIR) / config.FEATURES_DISCLOSURE_CACHE,
        Path(config.DATA_RAW_DIR) / config.EDGAR_DENOMINATOR_CACHE,
    ]
    mtimes = [p.stat().st_mtime for p in cache_paths if p.exists()]
    refreshed = (
        datetime.fromtimestamp(max(mtimes), tz=timezone.utc).strftime("%Y-%m-%d")
        if mtimes
        else "unknown"
    )

    broad = []
    if not row.empty:
        for theme in config.BROAD_DISCLOSURE_THEMES:
            hit = row.loc[row["theme"] == theme, "share_pct"]
            if not hit.empty and float(hit.iloc[0]) > config.SHARE_HIGH_THRESHOLD_PCT:
                broad.append(theme)

    return {
        "as_of": as_of,
        "denominator": denominator,
        "capped_themes": capped,
        "cache_refreshed": refreshed,
        "broad_themes": broad,
    }
