"""Explainability. SHAP is used when installed; exact linear contributions otherwise.

Contributions are in the raw model's output space (log-odds for LR/XGBoost, probability
for Random Forest TreeExplainer) and positive values favour Team A (team1).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LABELS = {
    "elo_diff": "Rating (Elo) difference", "form5_diff": "Form, last 5 matches",
    "form10_diff": "Form, last 10 matches", "h2h_rate": "Head-to-head record",
    "h2h_n": "Head-to-head sample size", "exp_diff": "Experience (matches played)",
    "rest_diff": "Days of rest", "toss_t1": "Won the toss", "toss_bat_t1": "Batting first",
    "venue_bat_first_rate": "Venue favours batting first",
}


def _base(model):
    return model[-1] if hasattr(model, "steps") else model


def _shap_values(bundle: dict, X: pd.DataFrame) -> tuple[np.ndarray, str]:
    model, feats = bundle["model"], bundle["features"]
    X = X[feats]
    try:
        import shap
        est = _base(model)
        if hasattr(model, "steps"):  # scaler + linear model
            Z = model[:-1].transform(X)
            bg = model[:-1].transform(bundle["background"][feats])
            ex = shap.LinearExplainer(est, bg)
            sv = ex.shap_values(Z)
        else:
            ex = shap.TreeExplainer(est)
            sv = ex.shap_values(X)
        if isinstance(sv, list):
            sv = sv[1]
        sv = np.asarray(sv)
        if sv.ndim == 3:
            sv = sv[:, :, 1]
        return sv, "shap"
    except Exception:
        pass
    if hasattr(model, "steps"):  # exact for a linear model: coef * standardized value
        Z = model[:-1].transform(X)
        Zbg = model[:-1].transform(bundle["background"][feats]).mean(axis=0)
        return (Z - Zbg) * _base(model).coef_[0], "linear-coefficients"
    imp = getattr(_base(model), "feature_importances_", np.zeros(len(feats)))
    return np.tile(imp, (len(X), 1)) * 0.0, "unavailable"


def explain_row(bundle: dict, row: dict, top: int = 8) -> dict:
    X = pd.DataFrame([row])[bundle["features"]]
    sv, method = _shap_values(bundle, X)
    items = [{"feature": f, "label": LABELS.get(f, f), "value": float(row[f]),
              "contribution": float(sv[0][i])} for i, f in enumerate(bundle["features"])]
    items.sort(key=lambda d: abs(d["contribution"]), reverse=True)
    return {"method": method, "top": items[:top],
            "note": "Positive values push towards Team A winning, negative towards Team B."}


def global_importance(bundle: dict) -> dict:
    X = bundle["background"]
    sv, method = _shap_values(bundle, X)
    if method == "unavailable":
        imp = getattr(_base(bundle["model"]), "feature_importances_", None)
        vals = imp if imp is not None else np.zeros(len(bundle["features"]))
        method = "model-feature-importances"
    else:
        vals = np.abs(sv).mean(axis=0)
    items = sorted(({"feature": f, "label": LABELS.get(f, f), "importance": float(v)}
                    for f, v in zip(bundle["features"], vals)), key=lambda d: -d["importance"])
    return {"method": method, "items": items}
