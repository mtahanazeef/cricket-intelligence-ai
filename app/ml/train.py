"""Pre-match model training: Logistic Regression vs Random Forest vs XGBoost.

Protocol (all chronological, no shuffling):
  train 60% -> hyperparameter search with TimeSeriesSplit, refit on whole train block
  val   20% -> model selection (raw log loss) + Platt calibration fit
  test  20% -> final, untouched report (raw and calibrated)
"""
from __future__ import annotations

import itertools
import logging
import warnings
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .common import PlattCalibrator, chronological_split, metrics
from .features import FEATURES, elo_expect

log = logging.getLogger(__name__)

try:  # optional at import time; skipped with a warning if absent
    from xgboost import XGBClassifier
except Exception:  # pragma: no cover
    XGBClassifier = None

MIN_ROWS = 300
PROMOTION = {"min_test_rows": 100, "margin_vs_active": 0.002, "max_worse_than_elo": 0.002}


def _grids(seed: int):
    yield "logistic_regression", lambda **p: make_pipeline(
        StandardScaler(), LogisticRegression(max_iter=2000, **p)), [{"C": c} for c in (0.01, 0.1, 1.0, 10.0)]
    yield "random_forest", lambda **p: RandomForestClassifier(
        n_estimators=200, random_state=seed, n_jobs=-1, **p), [
        {"max_depth": d, "min_samples_leaf": l} for d, l in itertools.product((3, 5, 8), (10, 30))]
    if XGBClassifier is not None:
        yield "xgboost", lambda **p: XGBClassifier(
            n_estimators=200, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
            eval_metric="logloss", random_state=seed, n_jobs=1, verbosity=0, **p), [
            {"max_depth": d, "min_child_weight": w} for d, w in itertools.product((2, 3, 4), (5, 20))]
    else:  # pragma: no cover
        log.warning("xgboost not installed - skipping XGBoost candidate")


def _cv_logloss(make, params, X, y, splits=4):
    losses = []
    for tr, te in TimeSeriesSplit(n_splits=splits).split(X):
        if len(set(y.iloc[tr])) < 2:
            continue
        m = make(**params).fit(X.iloc[tr], y.iloc[tr])
        losses.append(log_loss(y.iloc[te], np.clip(m.predict_proba(X.iloc[te])[:, 1], 1e-6, 1 - 1e-6), labels=[0, 1]))
    return float(np.mean(losses)) if losses else float("inf")


def baselines(test: pd.DataFrame) -> dict:
    p_elo = np.array([elo_expect(d) for d in test["elo_diff"]])
    return {"coin_flip": metrics(test["y"], np.full(len(test), 0.5)),
            "elo_only": metrics(test["y"], p_elo)}


def predict_bundle(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    raw = bundle["model"].predict_proba(X[bundle["features"]])[:, 1]
    return bundle["calibrator"].transform(raw)


def train_prematch(table: pd.DataFrame, seed: int = 42, active_bundle: dict | None = None) -> dict:
    """Return {'bundle','report','promote','promote_reasons'}. Raises ValueError if too little data."""
    if len(table) < MIN_ROWS:
        raise ValueError(f"Need at least {MIN_ROWS} decisive matches to train, got {len(table)}")
    train, val, test = chronological_split(table, 0.6, 0.2)
    Xtr, ytr, Xva, yva, Xte, yte = train[FEATURES], train["y"], val[FEATURES], val["y"], test[FEATURES], test["y"]

    candidates, fitted = {}, {}
    for name, make, grid in _grids(seed):
        scored = sorted(((_cv_logloss(make, p, Xtr, ytr), i, p) for i, p in enumerate(grid)), key=lambda t: t[:2])
        cv_ll, _, best = scored[0]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = make(**best).fit(Xtr, ytr)
        raw_val = model.predict_proba(Xva)[:, 1]
        cal = PlattCalibrator().fit(raw_val, yva)
        raw_te = model.predict_proba(Xte)[:, 1]
        candidates[name] = {
            "best_params": best, "cv_log_loss_train": cv_ll,
            "validation_raw": metrics(yva, raw_val),
            "test_raw": metrics(yte, raw_te),
            "test_calibrated": metrics(yte, cal.transform(raw_te)),
        }
        fitted[name] = (model, cal)

    selected = min(candidates, key=lambda n: candidates[n]["validation_raw"]["log_loss"])
    model, cal = fitted[selected]
    base = baselines(test)
    sel_test = candidates[selected]["test_calibrated"]

    reasons, ok = [], True
    if len(test) < PROMOTION["min_test_rows"]:
        ok = False; reasons.append(f"test set too small ({len(test)})")
    if sel_test["log_loss"] >= base["coin_flip"]["log_loss"]:
        ok = False; reasons.append("does not beat coin-flip log loss")
    if sel_test["log_loss"] > base["elo_only"]["log_loss"] + PROMOTION["max_worse_than_elo"]:
        ok = False; reasons.append("worse than Elo-only baseline")
    if active_bundle is not None:
        try:
            act_ll = metrics(yte, predict_bundle(active_bundle, test))["log_loss"]
            if sel_test["log_loss"] > act_ll - PROMOTION["margin_vs_active"]:
                ok = False; reasons.append(f"not better than active model on same test set ({act_ll:.4f})")
        except Exception as e:  # incompatible old bundle -> allow
            reasons.append(f"active model not comparable: {e}")
    if ok:
        reasons.append("passed all promotion criteria")

    stats = {f: {"mean": float(train[f].mean()), "std": float(train[f].std() or 1.0),
                 "edges": [float(x) for x in np.unique(np.quantile(train[f], np.linspace(0, 1, 11)))]}
             for f in FEATURES}
    report = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "rows": {"train": len(train), "validation": len(val), "test": len(test)},
        "date_range": {"train_end": str(train["date"].max().date()),
                       "validation_end": str(val["date"].max().date()),
                       "test_end": str(test["date"].max().date())},
        "candidates": candidates, "selected": selected, "baselines": base,
        "promotion": {"eligible": ok, "reasons": reasons, "criteria": PROMOTION},
        "feature_stats": stats,
    }
    bundle = {"model": model, "calibrator": cal, "features": FEATURES, "name": selected,
              "background": train[FEATURES].sample(min(200, len(train)), random_state=seed),
              "report": report}
    from .explain import global_importance
    report["global_importance"] = global_importance(bundle)
    return {"bundle": bundle, "report": report, "promote": ok, "promote_reasons": reasons}


def psi(expected_edges, expected_n_bins, actual) -> float:
    """Population stability index of `actual` against training-time decile edges."""
    edges = np.array(expected_edges)
    if len(edges) < 3 or len(actual) == 0:
        return 0.0
    inner = edges[1:-1]
    exp = np.full(len(edges) - 1, 1.0 / (len(edges) - 1))
    act = np.bincount(np.searchsorted(inner, actual, side="right"), minlength=len(edges) - 1) / len(actual)
    act, exp = np.clip(act, 1e-4, None), np.clip(exp, 1e-4, None)
    return float(np.sum((act - exp) * np.log(act / exp)))
