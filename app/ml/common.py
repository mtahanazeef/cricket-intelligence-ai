"""Shared ML helpers: metrics, Platt calibration, chronological splitting, serialization."""
from __future__ import annotations

import io
import zlib

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score

EPS = 1e-6


def _logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p)).reshape(-1, 1)


class PlattCalibrator:
    """Sigmoid calibration fitted on a held-out chronological block."""

    def __init__(self) -> None:
        self.lr = LogisticRegression(C=1e6, max_iter=1000)

    def fit(self, p_raw, y):
        self.lr.fit(_logit(np.asarray(p_raw)), np.asarray(y))
        return self

    def transform(self, p_raw):
        return self.lr.predict_proba(_logit(np.asarray(p_raw)))[:, 1]


def metrics(y, p) -> dict:
    y, p = np.asarray(y), np.clip(np.asarray(p), EPS, 1 - EPS)
    out = {
        "n": int(len(y)),
        "accuracy": float(accuracy_score(y, p >= 0.5)),
        "log_loss": float(log_loss(y, p, labels=[0, 1])),
        "brier": float(brier_score_loss(y, p)),
    }
    out["auc"] = float(roc_auc_score(y, p)) if len(set(y)) == 2 else None
    return out


def chronological_split(df: pd.DataFrame, train=0.6, val=0.2, date_col="date", group_col=None):
    """Split by time (never random). With group_col, whole groups (matches) stay together."""
    df = df.sort_values(date_col).reset_index(drop=True)
    if group_col:
        order = df.drop_duplicates(group_col)[group_col].tolist()
        a, b = int(len(order) * train), int(len(order) * (train + val))
        g_tr, g_va = set(order[:a]), set(order[a:b])
        is_tr = df[group_col].isin(g_tr)
        is_va = df[group_col].isin(g_va)
        return df[is_tr], df[is_va], df[~is_tr & ~is_va]
    a, b = int(len(df) * train), int(len(df) * (train + val))
    return df.iloc[:a], df.iloc[a:b], df.iloc[b:]


def dump_bytes(obj) -> bytes:
    buf = io.BytesIO()
    joblib.dump(obj, buf)
    return zlib.compress(buf.getvalue(), 6)


def load_bytes(blob: bytes):
    return joblib.load(io.BytesIO(zlib.decompress(blob)))
