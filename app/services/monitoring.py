from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import ModelVersion, Prediction, PredictionOutcome, SyncLog
from app.ml.train import psi


def summary(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    total = db.execute(select(func.count()).select_from(Prediction)).scalar() or 0
    last24 = db.execute(select(func.count()).select_from(Prediction)
                        .where(Prediction.created_at >= now - timedelta(hours=24))).scalar() or 0
    per_ver = db.execute(select(Prediction.model_version_id, func.count(), func.avg(PredictionOutcome.brier),
                                func.avg(PredictionOutcome.log_loss), func.count(PredictionOutcome.prediction_id),
                                func.sum(cast(PredictionOutcome.correct, Integer)))
                         .outerjoin(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
                         .group_by(Prediction.model_version_id)).all()
    versions = []
    for vid, n, brier, ll, resolved, correct in per_ver:
        versions.append({"model_version_id": vid, "predictions": n, "resolved": resolved,
                         "accuracy": (correct / resolved) if resolved else None,
                         "brier": float(brier) if brier is not None else None,
                         "log_loss": float(ll) if ll is not None else None})
    res = [v for v in versions if v["resolved"]]
    n_res = sum(v["resolved"] for v in res)
    overall = {"resolved": n_res,
               "accuracy": sum(v["accuracy"] * v["resolved"] for v in res) / n_res if n_res else None,
               "brier": sum(v["brier"] * v["resolved"] for v in res) / n_res if n_res else None,
               "log_loss": sum(v["log_loss"] * v["resolved"] for v in res) / n_res if n_res else None}

    drift = {}
    act = db.execute(select(ModelVersion).where(ModelVersion.kind == "prematch", ModelVersion.status == "active")
                     .limit(1)).scalar()
    if act:
        stats = (act.report or {}).get("feature_stats", {})
        recent = db.execute(select(Prediction.features).where(Prediction.model_version_id == act.id)
                            .order_by(Prediction.created_at.desc()).limit(500)).scalars().all()
        if len(recent) >= 30:
            for f, s in stats.items():
                vals = np.array([r[f] for r in recent if f in r], dtype=float)
                if len(vals):
                    p = psi(s["edges"], 10, vals)
                    drift[f] = {"psi": round(p, 4), "level": "high" if p > 0.25 else "moderate" if p > 0.1 else "low"}
        else:
            drift = {"note": f"need >= 30 predictions with the active model (have {len(recent)})"}

    week = now - timedelta(days=7)
    fails = db.execute(select(SyncLog.job, func.count()).where(SyncLog.status == "failed", SyncLog.started_at >= week)
                       .group_by(SyncLog.job)).all()
    live = db.execute(select(SyncLog.status).where(SyncLog.job == "sync-live").order_by(SyncLog.id.desc())
                      .limit(50)).scalars().all()
    ok = [s for s in live if s in ("success", "skipped")]
    return {"generated_at": now.isoformat(),
            "predictions": {"total": total, "last_24h": last24},
            "accuracy_after_outcomes": overall, "by_model_version": versions, "feature_drift_psi": drift,
            "sync_failures_7d": {j: n for j, n in fails},
            "provider_availability_last_50": (len(ok) / len(live)) if live else None,
            "note": "Accuracy/Brier/log loss use only predictions whose match result has been recorded."}
