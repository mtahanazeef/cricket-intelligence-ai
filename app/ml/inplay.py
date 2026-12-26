"""In-play win-probability models (separate model for innings 1 and innings 2).

Trained offline on over-end match states from historical ODIs. At serve time the
engine only runs predict_proba on a single state; it never trains.
Ties / no-results are excluded from training, so they are NOT modelled (reported as null).
"""
from __future__ import annotations

import warnings
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .common import PlattCalibrator, chronological_split, metrics

F1 = ["balls_bowled", "runs", "wickets", "crr", "last5_rate", "elo_diff_bat"]
F2 = ["balls_left", "runs_needed", "wickets_left", "crr", "rrr", "rr_gap",
      "last5_rate", "target", "elo_diff_bat"]
FEATS = {1: F1, 2: F2}


def state_features(s: dict, innings: int, elo_diff_bat: float = 0.0, total_balls: int = 300) -> dict:
    """Features for one state dict with keys runs, wickets, balls (+target for innings 2, last5_runs, last5_overs)."""
    balls = max(int(s["balls"]), 1)
    crr = 6.0 * s["runs"] / balls
    l5o = max(s.get("last5_overs") or 0, 1)
    f = {"crr": crr, "last5_rate": (s.get("last5_runs") or 0) / l5o, "elo_diff_bat": elo_diff_bat}
    if innings == 1:
        f.update(balls_bowled=int(s["balls"]), runs=int(s["runs"]), wickets=int(s["wickets"]))
    else:
        left = max(total_balls - int(s["balls"]), 0)
        need = s["target"] - s["runs"]
        rrr = 6.0 * need / left if left > 0 else (99.0 if need > 0 else 0.0)
        f.update(balls_left=left, runs_needed=need, wickets_left=10 - int(s["wickets"]),
                 rrr=min(rrr, 99.0), rr_gap=crr - min(rrr, 99.0), target=s["target"])
    return f


def build_state_table(states: pd.DataFrame, prematch: pd.DataFrame) -> pd.DataFrame:
    """Join over-end states with pre-match Elo difference (from the batting team's view)."""
    elo = prematch.set_index("source_id")[["team1", "elo_diff"]]
    df = states.merge(elo, left_on="source_id", right_index=True, how="inner")
    df["elo_diff_bat"] = np.where(df["batting_team"] == df["team1"], df["elo_diff"], -df["elo_diff"])
    df["date"] = pd.to_datetime(df["date"])
    rows = []
    for r in df.to_dict("records"):
        f = state_features(r, r["innings"], r["elo_diff_bat"], int(r["match_overs"] * 6))
        rows.append({**f, "innings": r["innings"], "source_id": r["source_id"], "date": r["date"],
                     "y": int(r["batting_won"])})
    return pd.DataFrame(rows)


def _candidates(seed):
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=3000)),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_depth=4, learning_rate=0.06, max_iter=250, min_samples_leaf=100,
            l2_regularization=1.0, random_state=seed),
    }


def train_inplay(table: pd.DataFrame, innings: int, seed: int = 42, min_rows: int = 2000) -> dict:
    t = table[table["innings"] == innings]
    if len(t) < min_rows:
        raise ValueError(f"Innings {innings}: need >= {min_rows} state rows, got {len(t)}")
    feats = FEATS[innings]
    tr, va, te = chronological_split(t, 0.6, 0.2, group_col="source_id")
    results, fitted = {}, {}
    for name, model in _candidates(seed).items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model.fit(tr[feats], tr["y"])
        raw_va, raw_te = model.predict_proba(va[feats])[:, 1], model.predict_proba(te[feats])[:, 1]
        cal = PlattCalibrator().fit(raw_va, va["y"])
        results[name] = {"validation_raw": metrics(va["y"], raw_va), "test_raw": metrics(te["y"], raw_te),
                         "test_calibrated": metrics(te["y"], cal.transform(raw_te))}
        fitted[name] = (model, cal)
    sel = min(results, key=lambda n: results[n]["validation_raw"]["log_loss"])
    model, cal = fitted[sel]
    report = {"innings": innings, "trained_at": datetime.now(timezone.utc).isoformat(),
              "rows": {"train": len(tr), "validation": len(va), "test": len(te)},
              "candidates": results, "selected": sel,
              "baseline_coin_flip": metrics(te["y"], np.full(len(te), 0.5)),
              "note": "Ties and no-results are excluded; DLS/reduced-over matches are excluded."}
    return {"bundle": {"model": model, "calibrator": cal, "features": feats, "name": sel,
                       "innings": innings, "report": report}, "report": report}


def predict_inplay(bundle: dict, state: dict, team_a_batting: bool, elo_diff_a_minus_b: float = 0.0,
                   total_balls: int = 300) -> dict:
    """Win probabilities for Team A / Team B from a single match state."""
    inn = bundle["innings"]
    elo_bat = elo_diff_a_minus_b if team_a_batting else -elo_diff_a_minus_b
    f = state_features(state, inn, elo_bat, total_balls)
    X = pd.DataFrame([f])[bundle["features"]]
    p_bat = float(bundle["calibrator"].transform(bundle["model"].predict_proba(X)[:, 1])[0])
    p_a = p_bat if team_a_batting else 1 - p_bat
    return {"team_a_win": p_a, "team_b_win": 1 - p_a, "tie": None, "no_result": None,
            "model": bundle["name"], "innings": inn,
            "predicted_at": datetime.now(timezone.utc).isoformat(),
            "note": "Tie/no-result are not modelled."}
