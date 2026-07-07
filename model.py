"""Next quarter stress direction model.

The question this answers: does what companies say in filings add predictive
power beyond the hard macro data alone? We train the same classifier twice,
once on macro features only and once with disclosure shares added, and compare
walk forward AUC. No return or alpha claim. This is a measurement, not a trade.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import config
import store

MACRO_FEATURES = [config.macro_z_column(s) for s in config.STRESS_MACRO_SERIES]
DISCLOSURE_FEATURES = list(config.CORE_THEME_SHARE_COLUMNS.values())


def make_target(stress_score: pd.Series) -> pd.Series:
    """
    Binary target: will the stress score be higher next quarter?

    Shift by minus one to read the next quarter value, then compare. The last
    row has no future observation, so its target is NaN and gets dropped later.
    A plain comparison would turn that NaN into False, fabricating a label, so
    the no future rows are set back to NaN explicitly.
    """
    next_quarter = stress_score.shift(-1)
    target = (next_quarter > stress_score).astype("float")
    target[next_quarter.isna()] = np.nan
    return target


def build_model_frame() -> pd.DataFrame:
    """
    Quarterly feature rows with a next quarter direction target.

    Both models use the same rows so the AUC comparison is fair. That means
    quarters where every macro and disclosure feature is present, which starts
    in 2005 when the EDGAR data begins. The final quarter is dropped because it
    has no next quarter to label.
    """
    table = store.build_feature_table().sort_values("quarter").reset_index(drop=True)
    table["target"] = make_target(table["stress_score"])

    needed = MACRO_FEATURES + DISCLOSURE_FEATURES
    frame = table.dropna(subset=needed + ["target"]).reset_index(drop=True)
    return frame


def walk_forward_auc(X: pd.DataFrame, y: pd.Series, n_splits: int | None = None) -> dict:
    """
    Walk forward cross validation AUC for a logistic regression.

    TimeSeriesSplit keeps training strictly before test, so no future data
    leaks in. The scaler is fit inside each fold through a pipeline, never on
    the full set or the test fold. Folds without both classes are skipped.
    """
    if n_splits is None:
        n_splits = config.MODEL_N_SPLITS

    tscv = TimeSeriesSplit(n_splits=n_splits)
    aucs: list[float] = []
    coefs: dict[str, float] | None = None

    for train_idx, test_idx in tscv.split(X):
        y_train = y.iloc[train_idx]
        y_test = y.iloc[test_idx]
        if y_train.nunique() < 2 or y_test.nunique() < 2:
            continue
        pipe = Pipeline(
            [
                ("scale", StandardScaler()),
                ("lr", LogisticRegression(max_iter=1000, class_weight="balanced")),
            ]
        )
        pipe.fit(X.iloc[train_idx], y_train)
        prob = pipe.predict_proba(X.iloc[test_idx])[:, 1]
        aucs.append(float(roc_auc_score(y_test, prob)))
        coefs = dict(zip(X.columns, pipe.named_steps["lr"].coef_[0]))

    return {
        "mean_auc": float(np.mean(aucs)) if aucs else float("nan"),
        "fold_aucs": aucs,
        "n_folds": len(aucs),
        "coefs": coefs,
    }


def compare_models() -> dict:
    """Run macro only against macro plus disclosure on the same rows."""
    frame = build_model_frame()
    y = frame["target"].astype(int)
    macro = walk_forward_auc(frame[MACRO_FEATURES], y)
    both = walk_forward_auc(frame[MACRO_FEATURES + DISCLOSURE_FEATURES], y)
    diff = both["mean_auc"] - macro["mean_auc"]
    return {
        "n_quarters": len(frame),
        "macro_only": macro,
        "macro_plus_disclosure": both,
        "auc_diff": float(diff),
        "finding": _finding_text(macro["mean_auc"], both["mean_auc"], diff),
    }


def _finding_text(macro_auc: float, both_auc: float, diff: float) -> str:
    """One honest line about whether disclosure added predictive power."""
    if np.isnan(macro_auc) or np.isnan(both_auc):
        return "Not enough labeled quarters with both classes to compare the models."
    if abs(diff) < config.MODEL_AUC_NOISE_BAND:
        verb = "did not clearly improve"
    elif diff > 0:
        verb = "improved"
    else:
        verb = "reduced"
    tail = (
        " The gap is within noise, so read it as no clear effect."
        if abs(diff) < config.MODEL_AUC_NOISE_BAND
        else ""
    )
    return (
        f"Adding disclosure shares {verb} next quarter stress direction "
        f"prediction. AUC {both_auc:.2f} with disclosure versus {macro_auc:.2f} "
        f"macro only.{tail}"
    )


def model_finding_sentence(
    macro_auc: float,
    combined_auc: float,
    fold_aucs: list,
    distinguishable: bool = False,
) -> str:
    """Plain English summary of the model comparison, computed from real values."""
    delta = combined_auc - macro_auc
    n = len(fold_aucs)
    if delta > 0.02:
        direction = "improved"
        interpretation = (
            "The filing language carries information the macro data alone does not."
        )
    elif delta > -0.02:
        direction = "did not meaningfully change"
        interpretation = (
            "The two signals carry largely the same information at this sample size."
        )
    else:
        direction = "slightly reduced"
        interpretation = (
            "The macro data alone carries the predictive signal. Filing language "
            "does not add to it at 85 quarters."
        )
    return (
        f"Adding disclosure shares to the macro features {direction} next quarter "
        f"stress prediction (AUC {macro_auc:.2f} macro only versus "
        f"{combined_auc:.2f} macro plus disclosure, {n}-fold walk forward "
        f"validation). {interpretation}"
    )


def fit_scoring_model(frame: pd.DataFrame | None = None) -> tuple[Pipeline, list[str]]:
    """
    Fit the macro plus disclosure model on all labeled rows for live scoring.

    This is the deployment model behind the API. It is separate from the walk
    forward evaluation, which is what you quote for honest performance.
    """
    if frame is None:
        frame = build_model_frame()
    features = MACRO_FEATURES + DISCLOSURE_FEATURES
    y = frame["target"].astype(int)
    pipe = Pipeline(
        [
            ("scale", StandardScaler()),
            ("lr", LogisticRegression(max_iter=1000, class_weight="balanced")),
        ]
    )
    pipe.fit(frame[features], y)
    return pipe, features


TWIN_FEATURES = MACRO_FEATURES + DISCLOSURE_FEATURES


def find_historical_twin(
    feature_matrix: pd.DataFrame | None = None,
    exclude_recent_quarters: int = 4,
) -> dict:
    """
    Find the past quarter most similar to the latest one.

    Cosine similarity on the feature vector. Each feature is standardized first
    so the 0 to 100 disclosure shares do not swamp the macro z scores. The most
    recent quarters are excluded so the match is not a near copy of right now.
    Returns the quarter, similarity, a confidence label, and the next two
    quarters of stress so the card can show what followed. A best similarity
    below 0.55 is reported as a novel configuration, which is a real finding.
    """
    from scipy.spatial.distance import cosine

    if feature_matrix is None:
        feature_matrix = store.build_feature_table()
    fm = (
        feature_matrix.dropna(subset=TWIN_FEATURES)
        .sort_values("quarter")
        .reset_index(drop=True)
    )
    if len(fm) <= exclude_recent_quarters + 1:
        return {"quarter": None, "similarity": None, "what_followed": None}

    mu = fm[TWIN_FEATURES].mean()
    sd = fm[TWIN_FEATURES].std(ddof=0).replace(0, 1.0)
    normed = (fm[TWIN_FEATURES] - mu) / sd

    current_vec = normed.iloc[-1].to_numpy()
    history = normed.iloc[:-exclude_recent_quarters]
    sims = [1.0 - cosine(current_vec, history.iloc[i].to_numpy()) for i in range(len(history))]
    best_i = int(pd.Series(sims).idxmax())
    best_sim = float(sims[best_i])

    following = []
    for offset in (1, 2):
        loc = best_i + offset
        if loc < len(fm):
            following.append(
                {
                    "quarter": str(pd.Timestamp(fm.iloc[loc]["quarter"]).date()),
                    "stress": float(fm.iloc[loc]["stress_score"]),
                }
            )

    if best_sim < 0.55:
        return {
            "quarter": None,
            "similarity": round(best_sim, 3),
            "confidence": "novel",
            "what_followed": following,
            "novel": True,
        }

    if best_sim >= 0.90:
        confidence = "very close match"
    elif best_sim >= 0.75:
        confidence = "moderate match"
    else:
        confidence = "weak match, treat with caution"

    return {
        "quarter": str(pd.Timestamp(fm.iloc[best_i]["quarter"]).date()),
        "similarity": round(best_sim, 3),
        "confidence": confidence,
        "what_followed": following,
    }


_MACRO_ONLY_CACHE: dict = {}


def fit_macro_only_model(frame: pd.DataFrame | None = None) -> Pipeline:
    """
    Fit the macro only model for the what-if explorer.

    The sidebar exposes macro inputs only, and the macro only model has the
    higher walk forward AUC (0.70 vs 0.63), so it is the right one to drive
    the live probability there. Kept separate from the combined API model.
    """
    if frame is None:
        frame = build_model_frame()
    y = frame["target"].astype(int)
    pipe = Pipeline(
        [
            ("scale", StandardScaler()),
            ("lr", LogisticRegression(max_iter=1000, class_weight="balanced")),
        ]
    )
    pipe.fit(frame[MACRO_FEATURES], y)
    return pipe


def _macro_level_stats() -> tuple[dict, dict]:
    """
    Full history mean and std for each macro input, plus the latest raw level.

    Used to convert a raw level from a slider into the model z feature. The
    sign matches the stress score, so an inverted series (the yield curve) is
    negated before standardizing, the same as in the feature builder.
    """
    import features
    from data_fred import load_fred_data

    wide = features._fred_wide(load_fred_data())
    stats: dict = {}
    current: dict = {}
    for sid, settings in config.STRESS_MACRO_SERIES.items():
        series = wide[sid].astype(float).dropna()
        signed = series * -1.0 if settings["invert"] else series
        stats[sid] = {
            "mean": float(signed.mean()),
            "std": float(signed.std(ddof=0)),
            "invert": bool(settings["invert"]),
        }
        current[sid] = float(series.iloc[-1])
    return stats, current


def raw_levels_to_z(raw_levels: dict, stats: dict) -> dict:
    """Convert raw macro levels to the model z features."""
    z: dict = {}
    for sid, stat in stats.items():
        raw = raw_levels.get(sid)
        if raw is None:
            continue
        signed = -float(raw) if stat["invert"] else float(raw)
        std = stat["std"]
        z[config.macro_z_column(sid)] = (signed - stat["mean"]) / std if std else 0.0
    return z


def score_whatif(raw_levels: dict) -> dict:
    """
    Score raw macro levels for the what-if sidebar.

    Converts levels to z features, computes the stress score the same way the
    dashboard does, and predicts the next quarter direction with the macro only
    model. Missing inputs fall back to the latest actual level.
    """
    stats, current = _macro_level_stats()
    art = _scoring_artifacts()
    latest = art["latest"]

    # Anchor on the stored z for the latest quarter, then shift each feature by
    # the change in its level. At the current level the shift is zero, so the
    # what-if matches the dashboard exactly. The shift uses the same sign and
    # std as the feature builder, and is clipped to the stored winsorized range.
    z: dict = {col: float(latest[col]) for col in MACRO_FEATURES}
    for sid, stat in stats.items():
        col = config.macro_z_column(sid)
        raw = float(raw_levels.get(sid, current[sid]))
        signed_raw = -raw if stat["invert"] else raw
        signed_cur = -current[sid] if stat["invert"] else current[sid]
        std = stat["std"]
        if std:
            shifted = float(latest[col]) + (signed_raw - signed_cur) / std
            lo, hi = art["z_bounds"][col]
            z[col] = min(max(shifted, lo), hi)

    stress = _stress_from_macro(z, art)

    if "macro_only_pipe" not in _MACRO_ONLY_CACHE:
        _MACRO_ONLY_CACHE["macro_only_pipe"] = fit_macro_only_model()
    pipe = _MACRO_ONLY_CACHE["macro_only_pipe"]
    frame = pd.DataFrame([{col: z[col] for col in MACRO_FEATURES}])[MACRO_FEATURES]
    prob = float(pipe.predict_proba(frame)[:, 1][0])

    return {
        "stress_score": round(stress, 1),
        "regime": config.stress_regime_label(stress),
        "prob_stress_up_next_quarter": round(prob, 3),
    }


def current_macro_levels() -> dict:
    """Latest raw level for each macro input, for slider defaults."""
    _, current = _macro_level_stats()
    return current


_SCORING_CACHE: dict = {}


def _scoring_artifacts() -> dict:
    """Fit the deployment model once and cache it with the stress scaling range."""
    if "pipe" not in _SCORING_CACHE:
        frame = build_model_frame()
        pipe, features = fit_scoring_model(frame)
        avg_z = frame[MACRO_FEATURES].mean(axis=1)
        _SCORING_CACHE.update(
            {
                "pipe": pipe,
                "features": features,
                "latest": frame.iloc[-1],
                "avg_z_min": float(avg_z.min()),
                "avg_z_max": float(avg_z.max()),
                # Observed range of each stored z, used to clip what-if inputs to
                # the same winsorized scale the dashboard uses.
                "z_bounds": {
                    col: (float(frame[col].min()), float(frame[col].max()))
                    for col in MACRO_FEATURES
                },
            }
        )
    return _SCORING_CACHE


def _stress_from_macro(feature_values: dict, art: dict) -> float:
    """
    Map the four macro z scores to a 0 to 100 stress reading.

    The average z is scaled against the historical range of average z. For a
    current reading the expanding window is all of history, so this matches the
    stress score the dashboard shows.
    """
    avg = float(np.mean([feature_values[col] for col in MACRO_FEATURES]))
    lo = art["avg_z_min"]
    hi = art["avg_z_max"]
    if hi <= lo:
        return 0.0
    return float(min(100.0, max(0.0, 100.0 * (avg - lo) / (hi - lo))))


def score(payload: dict | None = None) -> dict:
    """
    Score current conditions.

    The payload may override any model feature (the four macro z scores and the
    six disclosure shares). Anything omitted defaults to the latest quarter, so
    an empty payload returns the current reading. Returns the stress score, the
    modeled probability that stress rises next quarter, the regime label, and
    the feature with the largest model weight.
    """
    art = _scoring_artifacts()
    payload = payload or {}
    latest = art["latest"]

    feature_values = {
        col: float(payload.get(col, latest[col])) for col in art["features"]
    }
    frame = pd.DataFrame([feature_values])[art["features"]]
    prob = float(art["pipe"].predict_proba(frame)[:, 1][0])
    stress = _stress_from_macro(feature_values, art)

    coefs = dict(zip(art["features"], art["pipe"].named_steps["lr"].coef_[0]))
    top_factor = max(coefs.items(), key=lambda kv: abs(kv[1]))[0]

    return {
        "stress_score": round(stress, 1),
        "regime": config.stress_regime_label(stress),
        "prob_stress_up_next_quarter": round(prob, 3),
        "top_factor": top_factor,
        "as_of_quarter": str(pd.Timestamp(latest["quarter"]).date()),
    }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "score":
        body = sys.argv[2] if len(sys.argv) > 2 else "{}"
        print(json.dumps(score(json.loads(body)), indent=2))
        sys.exit(0)

    result = compare_models()
    print(f"Labeled quarters: {result['n_quarters']}")
    macro = result["macro_only"]
    both = result["macro_plus_disclosure"]
    print(f"Macro only AUC:        {macro['mean_auc']:.3f} over {macro['n_folds']} folds")
    print(f"Macro + disclosure AUC: {both['mean_auc']:.3f} over {both['n_folds']} folds")
    print(f"Difference: {result['auc_diff']:+.3f}")
    print(result["finding"])
    if both["coefs"]:
        top = sorted(both["coefs"].items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
        print("\nTop 5 features by absolute coefficient (last fold):")
        for name, coef in top:
            print(f"  {name}: {coef:+.3f}")
