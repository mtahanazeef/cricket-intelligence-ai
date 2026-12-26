"""Offline training jobs against the database (run as a separate process, never inside the web server)."""
from __future__ import annotations

import logging
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import PlayerStat
from app.ml.features import build_prematch_table
from app.ml.players import TARGETS, train_player_target
from app.ml.train import MIN_ROWS, train_prematch
from app.services import ratings, registry

log = logging.getLogger(__name__)


def train_from_db(db: Session) -> dict:
    df = ratings.matches_frame(db)
    table, _ = build_prematch_table(df)
    if len(table) < MIN_ROWS:
        return {"skipped": f"only {len(table)} decisive matches; need {MIN_ROWS}"}
    _, active = registry.get_active(db, "prematch")
    res = train_prematch(table, active_bundle=active)
    row = registry.save_model(db, "prematch", res["bundle"], res["report"], res["report"]["selected"], res["promote"])
    out = {"prematch": {"version": row.version, "status": row.status, "reasons": res["promote_reasons"],
                        "selected": res["report"]["selected"]}}

    for kind, label in (("bat", "batting"), ("bowl", "bowling")):
        q = select(PlayerStat.player, PlayerStat.source_id, PlayerStat.date, PlayerStat.runs, PlayerStat.balls,
                   PlayerStat.wickets, PlayerStat.runs_conceded).where(PlayerStat.kind == kind)
        rows = pd.read_sql(q, db.connection())  # same connection/transaction as the session
        for tgt, (k, _, _) in TARGETS.items():
            if k != label:
                continue
            r = train_player_target(rows, tgt)
            ok = r["bundle"] is not None
            pr = registry.save_model(db, f"player_{tgt}", r["bundle"], r["report"],
                                     r["report"].get("selected", "n/a"), ok)
            out[f"player_{tgt}"] = {"status": pr.status, "reason": r["report"]["reason"]}
    ratings.invalidate()
    return out


def push_models(db: Session, folder: str) -> dict:
    """Upload models trained on your PC (scripts/train_local.py) so the deployed site uses them."""
    import json
    d = Path(folder)
    rep = json.loads((d / "report.json").read_text())
    out = {}
    for f in sorted(d.glob("*.joblib")):
        kind = f.stem
        bundle = joblib.load(f)
        report = rep.get(kind, {})
        if kind == "prematch":
            eligible = report.get("promotion", {}).get("eligible", False)
        elif kind.startswith("inplay"):
            sel = report.get("selected")
            eligible = bool(sel) and report["candidates"][sel]["test_calibrated"]["log_loss"] < \
                report["baseline_coin_flip"]["log_loss"]
        else:
            eligible = True  # player bundles are only written when they passed the exposure gate
        row = registry.save_model(db, kind, bundle, report, bundle.get("name", report.get("selected", "n/a")), eligible)
        out[kind] = row.status
    for k, v in rep.items():  # record player targets that were not exposed (no artifact)
        if k.startswith("player_") and not (d / f"{k}.joblib").exists():
            registry.save_model(db, k, None, v, "n/a", False)
            out[k] = "rejected"
    ratings.invalidate()
    return out
