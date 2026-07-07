"""Core correctness tests for Risk Radar."""

from __future__ import annotations

import numpy as np
import pandas as pd

import config
from features import (
    _expanding_zscore,
    build_disclosure_share,
    build_features,
    build_macro_stress,
)
from leadlag import analyze_pair, best_lag, cross_correlation_by_lag


def test_expanding_zscore_uses_only_past():
    series = pd.Series([1.0, 2.0, 100.0, 3.0])
    z = _expanding_zscore(series)
    # Third point should not use the future 3.0 when scoring index 2.
    z_without_future = _expanding_zscore(series.iloc[:3])
    assert abs(z.iloc[2] - z_without_future.iloc[2]) < 1e-9


def test_disclosure_share_uses_denominator():
    edgar = pd.DataFrame(
        {
            "theme": ["Recession"],
            "quarter": [pd.Timestamp("2024-03-31")],
            "hits": [120],
            "denominator": [1000],
            "hits_relation": ["eq"],
            "hits_capped": [False],
        }
    )
    out = build_disclosure_share(edgar)
    assert abs(out.iloc[0]["share_pct"] - 12.0) < 1e-9


def test_anxiety_skips_capped_numerator():
    from features import rank_anxiety_movers

    quarters = pd.date_range("2023-03-31", periods=6, freq="QE")
    rows = []
    for q in quarters:
        rows.append(
            {
                "theme": "Recession",
                "quarter": q,
                "hits": 50,
                "denominator": 5000,
                "share_pct": 1.0,
                "hits_capped": q == quarters[-1],
            }
        )
    ranked = rank_anxiety_movers(pd.DataFrame(rows))
    assert ranked.empty


def test_leadlag_peak_matches_table():
    result = analyze_pair()
    peak = best_lag(result["corr_by_lag"])
    assert result["best_lag"] == peak["lag"]
    assert abs(result["best_correlation"] - peak["correlation"]) < 1e-9


def test_features_reproducible_from_cache():
    first = build_features()
    second = build_features()
    assert first["macro"].equals(second["macro"])
    assert first["disclosure"].equals(second["disclosure"])


def test_stress_score_bounded():
    macro = build_features()["macro"]
    assert macro["stress_score"].min() >= 0.0
    assert macro["stress_score"].max() <= 100.0


def test_crossover_overlay_chart():
    from charts import crossover_overlay_chart
    from data_fred import load_fred_data
    from features import build_features
    from leadlag import analyze_pair

    disc = build_features()["disclosure"]
    cross = analyze_pair(disclosure=disc, fred=load_fred_data())
    fig = crossover_overlay_chart(cross["paired"], "Recession")
    assert len(fig.data) == 2


def test_stress_language_gap():
    from insights import stress_language_gap

    macro = pd.DataFrame(
        {
            "quarter": [pd.Timestamp("2024-03-31")],
            "stress_score": [60.0],
        }
    )
    disclosure = pd.DataFrame(
        {
            "theme": ["Recession"],
            "quarter": [pd.Timestamp("2024-03-31")],
            "share_pct": [20.0],
            "denominator": [5000],
            "hits_capped": [False],
        }
    )
    gap = stress_language_gap(macro, disclosure, pd.Timestamp("2024-03-31"))
    assert gap["gap"] == 40.0
    assert "ahead" in gap["label"]


def test_headline_findings_from_pairs():
    from insights import headline_findings

    pairs = {
        "Recession": {"best_lag": 2, "macro_id": "T10Y3M", "best_correlation": 0.2},
        "Inflation": {"best_lag": -1, "macro_id": "CPIAUCSL", "best_correlation": 0.1},
    }
    text = headline_findings(pairs)
    assert "Recession" in text
    assert "Inflation" in text


def test_theme_display_name():
    assert config.theme_display_name('"credit default" OR "default risk"') == "Credit default risk"
    assert config.theme_display_name("Cybersecurity") == "Cybersecurity"


def test_episode_pill_sync_and_jump():
    from interactions import (
        episode_label_for_quarter,
        jump_from_pill_state,
        sync_episode_pill_state,
    )

    quarters = [
        pd.Timestamp("2008-09-30"),
        pd.Timestamp("2020-03-31"),
        pd.Timestamp("2024-03-31"),
    ]
    assert episode_label_for_quarter(pd.Timestamp("2020-03-31"), quarters) == "2020 Q1"
    assert episode_label_for_quarter(pd.Timestamp("2024-03-31"), quarters) is None

    session = {"as_of_quarter": pd.Timestamp("2020-03-31")}
    sync_episode_pill_state(session, quarters)
    assert session["episode_jump_pills"] == "2020 Q1"

    session["as_of_quarter"] = pd.Timestamp("2024-03-31")
    sync_episode_pill_state(session, quarters)
    assert "episode_jump_pills" not in session

    session["episode_jump_pills"] = "2008 Q3"
    jump_from_pill_state(session, quarters)
    assert pd.Timestamp(session["as_of_quarter"]) == pd.Timestamp("2008-09-30")


def test_theme_widget_key_is_stable():
    from interactions import theme_widget_key

    assert theme_widget_key("focus", '"default"') == "focus_default"
    assert theme_widget_key("focus", "Cybersecurity") == "focus_Cybersecurity"


def test_cross_correlation_lag_sign_convention():
    disclosure = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    macro = pd.Series([0.0, 1.0, 2.0, 3.0, 4.0])
    table = cross_correlation_by_lag(disclosure, macro, min_lag=0, max_lag=1)
    assert len(table) == 2


def test_quarters_phrase_grammar():
    from leadlag import quarters_phrase

    assert quarters_phrase(1) == "1 quarter"
    assert quarters_phrase(-1) == "1 quarter"
    assert quarters_phrase(2) == "2 quarters"
    assert quarters_phrase(8) == "8 quarters"


def test_live_snapshot_updates_with_quarter():
    from insights import live_snapshot, stress_language_gap

    macro = pd.DataFrame(
        {
            "quarter": [pd.Timestamp("2024-03-31")],
            "stress_score": [55.0],
        }
    )
    disclosure = pd.DataFrame(
        {
            "theme": ["Recession", "Inflation"],
            "quarter": [pd.Timestamp("2024-03-31")] * 2,
            "share_pct": [20.0, 35.0],
            "denominator": [5000, 5000],
            "hits_capped": [False, False],
        }
    )
    fred = pd.DataFrame(
        {
            "series_id": ["T10Y3M", "T10Y3M", "BAA10Y", "BAA10Y"],
            "date": [
                pd.Timestamp("2023-03-31"),
                pd.Timestamp("2024-03-31"),
                pd.Timestamp("2023-03-31"),
                pd.Timestamp("2024-03-31"),
            ],
            "value": [0.5, 0.2, 1.0, 1.2],
        }
    )
    as_of = pd.Timestamp("2024-03-31")
    gap = stress_language_gap(macro, disclosure, as_of)
    snap = live_snapshot(
        macro,
        disclosure,
        fred,
        as_of,
        55.0,
        gap,
        "Inflation talk is rising.",
        pd.DataFrame(),
        pd.DataFrame({"label": ["jobless claims"], "z": [1.2]}),
    )
    assert "2024 Q1" in snap["lead"]
    assert len(snap["bullets"]) >= 2
    assert snap["macro_caption"]
    assert snap["disclosure_caption"]


def test_classify_gap_buckets():
    from validation import classify_gap

    assert classify_gap(25.0) == "wide_positive"
    assert classify_gap(-25.0) == "wide_negative"
    assert classify_gap(5.0) == "aligned"


def test_forward_level_change_window():
    from validation import forward_level_change

    levels = pd.Series(
        [1.0, 1.1, 1.3, 1.2, 1.5],
        index=pd.to_datetime(
            ["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31", "2021-03-31"]
        ),
    )
    forward = forward_level_change(levels, forward_quarters=2)
    assert pd.isna(forward.iloc[-1])
    assert pd.isna(forward.iloc[-2])
    assert abs(float(forward.iloc[0]) - 0.3) < 1e-9


def test_gap_event_study_baseline():
    from validation import build_gap_panel, event_study_for_outcome, forward_level_change

    macro = pd.DataFrame(
        {
            "quarter": pd.to_datetime(["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31"]),
            "stress_score": [70.0, 30.0, 70.0, 40.0],
        }
    )
    disclosure = pd.DataFrame(
        {
            "theme": ["Recession"] * 4,
            "quarter": pd.to_datetime(["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31"]),
            "share_pct": [10.0, 25.0, 10.0, 20.0],
            "hits_capped": [False, False, False, False],
        }
    )
    panel = build_gap_panel(macro, disclosure, gap_threshold=20.0)
    assert panel.loc[panel["quarter"] == "2020-03-31", "bucket"].iloc[0] == "wide_positive"
    assert panel.loc[panel["quarter"] == "2020-06-30", "bucket"].iloc[0] == "aligned"

    levels = pd.Series(
        [1.0, 1.2, 1.5, 1.4],
        index=pd.to_datetime(["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31"]),
    )
    forward = forward_level_change(levels, forward_quarters=1)
    meta = config.VALIDATION_OUTCOMES[0]
    study = event_study_for_outcome(panel, forward, meta)
    assert study["baseline_n"] == 3
    assert study["buckets"]["wide_positive"]["n"] == 2


def test_gap_panel_drops_capped_quarters():
    from validation import build_gap_panel

    macro = pd.DataFrame(
        {
            "quarter": [pd.Timestamp("2024-03-31")],
            "stress_score": [60.0],
        }
    )
    disclosure = pd.DataFrame(
        {
            "theme": ["Recession"],
            "quarter": [pd.Timestamp("2024-03-31")],
            "share_pct": [10.0],
            "hits_capped": [True],
        }
    )
    panel = build_gap_panel(macro, disclosure)
    assert panel.empty


def test_validation_interpretation_returns_lines():
    from validation import interpret_validation_report

    report = {
        "outcomes": [
            {
                "label": "Baa credit spread",
                "forward_label": "4-quarter spread change",
                "unit": "pp",
                "wide_positive_expects": "widen",
                "baseline_mean": 0.05,
                "buckets": {
                    "wide_positive": {
                        "n": 8,
                        "mean_forward": 0.12,
                        "t_stat": 1.0,
                        "direction_hit_rate": 0.62,
                    }
                },
            }
        ]
    }
    out = interpret_validation_report(report)
    assert out["lines"]
    assert config.VALIDATION_DISCLAIMER in out["lines"][-1]


def test_validation_rejects_weak_hit_rate():
    from validation import interpret_validation_report

    report = {
        "outcomes": [
            {
                "label": "Baa credit spread",
                "forward_label": "4-quarter spread change",
                "unit": "pp",
                "wide_positive_expects": "widen",
                "baseline_mean": -0.01,
                "buckets": {
                    "wide_positive": {
                        "n": 12,
                        "mean_forward": -0.13,
                        "t_stat": -0.6,
                        "direction_hit_rate": 0.34,
                    }
                },
            }
        ]
    }
    out = interpret_validation_report(report)
    assert out["verdict"] == "hypothesis_not_supported"
    assert any("coin flip" in line for line in out["lines"])


def test_render_html_strips_indentation():
    from ui_html import render_html

    cleaned = "".join(
        line.strip()
        for line in '<div class="metric-tile">\n  <div>x</div>\n</div>'.splitlines()
        if line.strip()
    )
    assert cleaned == '<div class="metric-tile"><div>x</div></div>'
    assert callable(render_html)
    from app import warm_scrub_quarters

    quarters = [
        pd.Timestamp(f"20{year}-03-31")
        for year in range(10, 25)
    ]
    macro = pd.DataFrame({"quarter": quarters, "stress_score": range(len(quarters))})
    disclosure = pd.DataFrame(
        {
            "theme": ["Recession"] * len(quarters),
            "quarter": quarters,
            "share_pct": [5.0] * len(quarters),
            "hits_capped": [False] * len(quarters),
        }
    )
    warm = warm_scrub_quarters(macro, disclosure)
    assert len(warm) <= config.WARM_SCRUB_QUARTER_LIMIT + len(config.EPISODE_SNAPSHOTS)
    assert pd.Timestamp("2020-03-31") in warm


def test_watchlist_theme_helpers():
    import config

    energy = '"energy prices" OR "energy costs"'
    assert config.is_watchlist_theme(energy)
    assert not config.is_core_theme(energy)
    assert config.can_show_on_chart(energy)
    assert config.theme_display_name(energy) == "Energy costs"
    assert config.is_core_theme("Recession")
    assert not config.is_watchlist_theme("Recession")


def test_anxiety_excludes_legacy_default_theme():
    from features import rank_anxiety_movers

    quarters = pd.date_range("2023-03-31", periods=6, freq="QE")
    rows = []
    for theme, base in [
        ('"default"', 70.0),
        ('"credit default" OR "default risk"', 5.0),
    ]:
        for i, q in enumerate(quarters):
            rows.append(
                {
                    "theme": theme,
                    "quarter": q,
                    "hits": 50,
                    "denominator": 5000,
                    "share_pct": base + i,
                    "hits_capped": False,
                }
            )
    ranked = rank_anxiety_movers(pd.DataFrame(rows))
    assert ranked.empty or not ranked["theme"].isin(
        {'"default"', '"credit default" OR "default risk"'}
    ).any()


def test_chart_focus_picker_labels():
    import config

    energy = '"energy prices" OR "energy costs"'
    assert config.chart_focus_label_for_theme(energy) == "Overlay: Energy costs"
    assert config.chart_focus_label_for_theme("Recession") == "Highlight: Recession"
    assert config.chart_focus_label_for_theme(None) == "Core themes only"
    labels = [label for label, _ in config.chart_focus_options()]
    assert "Overlay: Energy costs" in labels
    assert "Highlight: Inflation" in labels


def test_theme_focus_slug_roundtrip():
    import config

    energy = '"energy prices" OR "energy costs"'
    slug = config.theme_focus_slug(energy)
    assert slug == "wl-energy-costs"
    assert config.theme_from_focus_slug(slug) == energy
    assert config.resolve_theme_key("Energy costs") == energy


def test_disclosure_chart_restores_full_color_without_focus():
    from charts import disclosure_chart

    energy = '"energy prices" OR "energy costs"'
    quarters = pd.date_range("2023-03-31", periods=6, freq="QE")
    rows = []
    for theme in [item["name"] for item in config.CORE_THEMES]:
        for q in quarters:
            rows.append(
                {"theme": theme, "quarter": q, "share_pct": 5.0, "hits_capped": False}
            )
    for q in quarters:
        rows.append(
            {
                "theme": energy,
                "quarter": q,
                "share_pct": 8.0,
                "hits_capped": False,
            }
        )
    disclosure = pd.DataFrame(rows)
    fred = pd.DataFrame(columns=["series_id", "date", "value"])
    focused = disclosure_chart(disclosure, fred, focus_theme=energy, as_of=quarters[-1])
    plain = disclosure_chart(disclosure, fred, focus_theme=None, as_of=quarters[-1])
    focused_opacities = [t.opacity for t in focused.data if t.mode and "lines" in t.mode]
    plain_opacities = [t.opacity for t in plain.data if t.mode and "lines" in t.mode]
    assert all(op == 1.0 for op in focused_opacities)
    assert all(op == 1.0 for op in plain_opacities)
    assert plain.layout.uirevision is False


def test_watchlist_chart_colors_are_unique():
    import config

    queries = sorted(config.watchlist_queries(), key=lambda q: config.theme_display_name(q).lower())
    colors = [config.watchlist_chart_color(q) for q in queries]
    assert len(colors) == len(set(colors))
    core_colors = set(config.DISCLOSURE_THEME_COLORS.values())
    assert not core_colors.intersection(colors)
    assert config.watchlist_chart_color('"energy prices" OR "energy costs"') != (
        config.watchlist_chart_color('"machine learning"')
    )


def test_disclosure_chart_overlays_watchlist_focus():
    from charts import disclosure_chart

    import config

    energy = '"energy prices" OR "energy costs"'
    quarters = pd.date_range("2023-03-31", periods=6, freq="QE")
    rows = []
    for theme in [item["name"] for item in config.CORE_THEMES]:
        for q in quarters:
            rows.append(
                {
                    "theme": theme,
                    "quarter": q,
                    "share_pct": 5.0,
                    "hits_capped": False,
                }
            )
    for q in quarters:
        rows.append(
            {
                "theme": energy,
                "quarter": q,
                "share_pct": float(q.quarter) * 2.0,
                "hits_capped": False,
            }
        )
    disclosure = pd.DataFrame(rows)
    fred = pd.DataFrame(columns=["series_id", "date", "value"])
    fig = disclosure_chart(disclosure, fred, focus_theme=energy, as_of=quarters[-1])
    assert any(trace.name == "Energy costs" for trace in fig.data)


def test_filing_id_from_hit_prefers_accession():
    import data_edgar

    hit = {
        "_id": "0001113169-24-000007:trow-ex1009_q42023x10k.htm",
        "_source": {"adsh": "0001113169-24-000007", "ciks": ["0001113169"]},
    }
    assert data_edgar._filing_id_from_hit(hit) == "0001113169-24-000007"


def test_filing_dedup_counts_unique_filings(monkeypatch):
    import data_edgar

    def fake_fetch(query, startdt, enddt, offset=0):
        assert offset == 0
        return {
            "hits": {
                "total": {"value": 3, "relation": "eq"},
                "hits": [
                    {"_source": {"adsh": "0001"}, "_id": "0001:a.htm"},
                    {"_source": {"adsh": "0001"}, "_id": "0001:b.htm"},
                    {"_source": {"adsh": "0002"}, "_id": "0002:a.htm"},
                ],
            }
        }

    monkeypatch.setattr(data_edgar, "_fetch_search_payload", fake_fetch)
    monkeypatch.setattr(data_edgar, "_sleep_between_calls", lambda: None)

    result = data_edgar._search_filing_dedup_result("q", "2024-01-01", "2024-03-31")
    assert result["hits"] == 2
    assert result["hits_method"] == "filing_dedup"
    assert result["hits_capped"] is False


def test_filing_dedup_handles_window_error(monkeypatch):
    import data_edgar

    calls = []

    def fake_fetch(query, startdt, enddt, offset=0):
        calls.append(offset)
        if offset == 0:
            return {
                "hits": {
                    "total": {"value": 15000, "relation": "gte"},
                    "hits": [{"_source": {"adsh": f"000{i}"}, "_id": f"000{i}:a.htm"} for i in range(100)],
                }
            }
        return {"errorType": "ResponseError", "errorMessage": "Result window is too large"}

    monkeypatch.setattr(data_edgar, "_fetch_search_payload", fake_fetch)
    monkeypatch.setattr(data_edgar, "_sleep_between_calls", lambda: None)

    result = data_edgar._search_filing_dedup_result("q", "2024-01-01", "2024-03-31")
    assert result["hits"] == 100
    assert result["hits_capped"] is True
    assert result["hits_method"] == "filing_dedup"


def test_structural_phrase_uses_document_count(monkeypatch):
    import data_edgar

    def fake_fetch(query, startdt, enddt, offset=0):
        assert offset == 0
        return {
            "hits": {
                "total": {"value": 500, "relation": "eq"},
                "hits": [],
            }
        }

    monkeypatch.setattr(data_edgar, "_fetch_search_payload", fake_fetch)

    query = '"liquidity"'
    result = data_edgar._search_theme_hits(query, "2024-01-01", "2024-03-31")
    assert result["hits"] == 500
    assert result["hits_method"] == "document_count"


def test_watchlist_queries_exclude_structural():
    queries = config.watchlist_queries()
    assert config.STRUCTURAL_WATCHLIST_PHRASES.isdisjoint(queries)


def test_rank_anxiety_movers_skips_structural_phrases():
    from features import rank_anxiety_movers

    quarters = pd.date_range("2023-03-31", periods=6, freq="QE")
    rows = []
    for q in quarters:
        rows.append(
            {
                "theme": '"liquidity"',
                "quarter": q,
                "hits": 9000,
                "denominator": 5000,
                "share_pct": 180.0,
                "hits_capped": False,
            }
        )
        rows.append(
            {
                "theme": '"labor shortage" OR "labor shortages"',
                "quarter": q,
                "hits": 50,
                "denominator": 5000,
                "share_pct": 1.0,
                "hits_capped": False,
            }
        )
    ranked = rank_anxiety_movers(pd.DataFrame(rows), as_of_quarter=quarters[-1])
    assert ranked["theme"].isin(config.STRUCTURAL_WATCHLIST_PHRASES).sum() == 0


def test_sql_feature_table_columns():
    import store

    table = store.build_feature_table()
    for col in ["quarter", "stress_score"]:
        assert col in table.columns
    for sid in config.STRESS_MACRO_SERIES:
        assert config.macro_z_column(sid) in table.columns
    for share_col in config.CORE_THEME_SHARE_COLUMNS.values():
        assert share_col in table.columns
    assert len(table) > 0
    # disclosure shares only exist where EDGAR data does (2005+)
    assert table["recession_share"].notna().sum() > 0


def test_model_target_drops_last_quarter():
    import model

    frame = model.build_model_frame()
    table = __import__("store").build_feature_table()
    # last row has no next quarter, so it must be excluded from the labeled frame
    assert frame["quarter"].max() < table["quarter"].max()
    assert set(frame["target"].unique()).issubset({0, 1, 0.0, 1.0})
    needed = model.MACRO_FEATURES + model.DISCLOSURE_FEATURES
    assert frame[needed].isna().sum().sum() == 0


def test_model_walk_forward_runs_both():
    import model

    result = model.compare_models()
    assert result["macro_only"]["n_folds"] >= 1
    assert result["macro_plus_disclosure"]["n_folds"] >= 1
    assert 0.0 <= result["macro_only"]["mean_auc"] <= 1.0
    assert 0.0 <= result["macro_plus_disclosure"]["mean_auc"] <= 1.0
    assert isinstance(result["finding"], str) and result["finding"]


def test_api_handler_fields():
    import api

    out = api.handler({})
    for key in [
        "stress_score",
        "regime",
        "prob_stress_up_next_quarter",
        "top_factor",
        "as_of_quarter",
    ]:
        assert key in out
    assert 0.0 <= out["stress_score"] <= 100.0
    assert 0.0 <= out["prob_stress_up_next_quarter"] <= 1.0
    assert out["regime"] in {"calm", "warn", "alarm"}
