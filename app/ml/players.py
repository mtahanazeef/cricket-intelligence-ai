"""Player performance models (batting runs, wickets, strike rate, economy).

Honesty rules: features use only *prior* innings; each target is exposed only if the best
regression model beats the "recent average" baseline on a chronological test block by a
margin and has enough test rows. Otherwise the API must say "not enough evidence".
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MIN_PRIOR = 8
EXPOSE = {"min_test_rows": 150, "min_rel_improvement": 0.01}
FEATS = ["prior_mean_all", "prior_mean_5", "prior_mean_10", "prior_n", "prior_std"]

TARGETS = {
    "runs": ("batting", "runs", lambda d: d.assign(v=d["runs"])),
    "strike_rate": ("batting", "strike_rate", lambda d: d[d["balls"] >= 10].assign(v=lambda x: 100 * x["runs"] / x["balls"])),
    "wickets": ("bowling", "wickets", lambda d: d[d["balls"] >= 12].assign(v=d["wickets"])),
    "economy": ("bowling", "economy", lambda d: d[d["balls"] >= 12].assign(v=lambda x: x["runs_conceded"] / (x["balls"] / 6))),
}


def add_prior_features(d: pd.DataFrame) -> pd.DataFrame:
    d = d.sort_values(["date", "source_id"]).copy()
    g = d.groupby("player")["v"]
    d["prior_n"] = g.cumcount()
    d["prior_mean_all"] = g.transform(lambda s: s.shift(1).expanding().mean())
    d["prior_mean_5"] = g.transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    d["prior_mean_10"] = g.transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    d["prior_std"] = g.transform(lambda s: s.shift(1).expanding().std()).fillna(0.0)
    return d


def _models(seed):
    return {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
        "random_forest": RandomForestRegressor(n_estimators=150, max_depth=6, min_samples_leaf=30,
                                               random_state=seed, n_jobs=-1),
        "gradient_boosting": GradientBoostingRegressor(n_estimators=150, max_depth=3, learning_rate=0.05,
                                                       subsample=0.8, random_state=seed),
    }


def train_player_target(rows: pd.DataFrame, target: str, seed: int = 42) -> dict:
    """rows: batting or bowling table (columns per cricsheet.parse_match). Returns bundle+report."""
    _, _, prep = TARGETS[target]
    d = add_prior_features(prep(rows.assign(date=pd.to_datetime(rows["date"]))))
    d = d[d["prior_n"] >= MIN_PRIOR].sort_values("date").reset_index(drop=True)
    if len(d) < 500:
        return {"bundle": None, "report": {"target": target, "exposed": False,
                                           "reason": f"insufficient data ({len(d)} usable rows)"}}
    a, b = int(len(d) * 0.6), int(len(d) * 0.8)
    tr, va, te = d.iloc[:a], d.iloc[a:b], d.iloc[b:]
    res, fitted = {}, {}
    for name, m in _models(seed).items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m.fit(tr[FEATS], tr["v"])
        res[name] = {"val_mae": float(mean_absolute_error(va["v"], m.predict(va[FEATS]))),
                     "test_mae": float(mean_absolute_error(te["v"], m.predict(te[FEATS])))}
        fitted[name] = m
    sel = min(res, key=lambda n: res[n]["val_mae"])
    base = {"recent_10_avg": float(mean_absolute_error(te["v"], te["prior_mean_10"])),
            "career_avg": float(mean_absolute_error(te["v"], te["prior_mean_all"]))}
    best_base = min(base.values())
    improvement = (best_base - res[sel]["test_mae"]) / best_base
    exposed = len(te) >= EXPOSE["min_test_rows"] and improvement >= EXPOSE["min_rel_improvement"]
    report = {"target": target, "exposed": bool(exposed), "selected": sel, "candidates": res,
              "baselines": base, "relative_improvement_vs_best_baseline": float(improvement),
              "rows": {"train": len(tr), "validation": len(va), "test": len(te)},
              "reason": "passed" if exposed else "does not beat simple averages by the required margin"}
    return {"bundle": {"model": fitted[sel], "features": FEATS, "target": target, "report": report}
            if exposed else None, "report": report}


def forecast_player(bundle: dict, history_values: list[float]) -> dict | None:
    """history_values: the player's past per-innings values (oldest first)."""
    if bundle is None or len(history_values) < MIN_PRIOR:
        return None
    s = pd.Series(history_values, dtype=float)
    x = pd.DataFrame([{"prior_mean_all": s.mean(), "prior_mean_5": s.tail(5).mean(),
                       "prior_mean_10": s.tail(10).mean(), "prior_n": len(s),
                       "prior_std": float(s.std() or 0.0)}])[bundle["features"]]
    return {"target": bundle["target"], "expected": float(max(bundle["model"].predict(x)[0], 0.0)),
            "based_on_innings": len(s), "model_test_mae": bundle["report"]["candidates"][bundle["report"]["selected"]]["test_mae"]}
