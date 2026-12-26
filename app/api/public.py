from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ratelimit import TTLCache
from app.db.models import Match, ModelVersion, PlayerStat, Prediction, PredictionOutcome, SyncLog
from app.db.session import get_db
from app.ml.players import MIN_PRIOR, TARGETS, forecast_player
from app.services import monitoring, predictor, registry, stats
from app.sim import engine, loader

router = APIRouter(prefix="/api")
cache = TTLCache()
TEAM = Field(min_length=2, max_length=80)


class PredictIn(BaseModel):
    team_a: str = TEAM
    team_b: str = TEAM
    venue: str | None = Field(default=None, max_length=200)
    toss_winner: str | None = Field(default=None, max_length=80)
    toss_decision: Literal["bat", "field"] | None = None
    match_date: date | None = None


class SimIn(BaseModel):
    n: int = Field(default=10000, ge=1000, le=20000)


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    last_match = db.execute(select(func.max(Match.date))).scalar()
    n = db.execute(select(func.count()).select_from(Match)).scalar()
    last_sync = db.execute(select(SyncLog.finished_at).where(SyncLog.job == "sync-history", SyncLog.status == "success")
                           .order_by(SyncLog.id.desc()).limit(1)).scalar()
    return {"name": "Cricket Intelligence AI",
            "subtitle": "AI-Powered Cricket Predictions, Live Analytics & Tournament Intelligence",
            "matches": n, "latest_match_date": str(last_match) if last_match else None,
            "history_last_synced": last_sync.isoformat() if last_sync else None,
            "sources": [{"name": "Cricsheet (historical ball-by-ball data)", "url": "https://cricsheet.org"},
                        {"name": "Configured live provider", "url": None}],
            "disclaimer": "AI predictions are statistical estimates, not guarantees."}


@router.get("/teams")
def teams(min_matches: int = Query(20, ge=1, le=500), db: Session = Depends(get_db)):
    key = ("teams", min_matches)
    return cache.get(key) or (cache.set(key, v := stats.teams_table(db, min_matches), 300) or v)


@router.get("/teams/compare")
def compare(a: str = Query(min_length=2, max_length=80), b: str = Query(min_length=2, max_length=80),
            db: Session = Depends(get_db)):
    h2h = stats.head_to_head(db, a, b)
    try:
        pred = predictor.predict_prematch(db, a, b, save=False)
        pred = {k: pred[k] for k in ("prob_a", "prob_b", "confidence", "explanation", "model", "warnings")}
    except Exception:
        pred = None
    return {"a": stats.team_detail(db, a), "b": stats.team_detail(db, b), "head_to_head": h2h, "prediction": pred}


@router.get("/teams/{team}")
def team(team: str, db: Session = Depends(get_db)):
    return stats.team_detail(db, team)


@router.get("/matches")
def matches(team: str | None = Query(None, max_length=80), limit: int = Query(25, ge=1, le=100),
            offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)):
    return stats.match_history(db, team, limit, offset)


@router.post("/predict")
def predict(body: PredictIn, db: Session = Depends(get_db)):
    return predictor.predict_prematch(db, body.team_a, body.team_b, body.venue, body.toss_winner,
                                      body.toss_decision, body.match_date)


@router.get("/predictions")
def prediction_history(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
                       db: Session = Depends(get_db)):
    q = (select(Prediction, PredictionOutcome).outerjoin(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
         .order_by(desc(Prediction.created_at)).limit(limit).offset(offset))
    items = [{"id": p.id, "created_at": p.created_at.isoformat(), "team_a": p.team_a, "team_b": p.team_b,
              "match_date": str(p.match_date) if p.match_date else None, "prob_a": p.prob_a,
              "model_version_id": p.model_version_id,
              "outcome": None if o is None else {"winner": o.winner, "correct": o.correct}}
             for p, o in db.execute(q).all()]
    return {"total": db.execute(select(func.count()).select_from(Prediction)).scalar(), "items": items}


@router.get("/models")
def models(db: Session = Depends(get_db)):
    rows = db.execute(select(ModelVersion).where(ModelVersion.status.in_(["active", "archived", "rejected"]))
                      .order_by(desc(ModelVersion.id)).limit(60)).scalars().all()

    def brief(r: ModelVersion):
        rep = r.report or {}
        return {"id": r.id, "kind": r.kind, "version": r.version, "algorithm": r.algorithm, "status": r.status,
                "created_at": r.created_at.isoformat(), "rows": rep.get("rows"), "date_range": rep.get("date_range"),
                "candidates": rep.get("candidates"), "baselines": rep.get("baselines"),
                "promotion": rep.get("promotion"), "global_importance": rep.get("global_importance"),
                "reason": rep.get("reason"), "target": rep.get("target")}
    return {"models": [brief(r) for r in rows]}


@router.get("/monitoring")
def monitoring_summary(db: Session = Depends(get_db)):
    v = cache.get("mon") or (cache.set("mon", s := monitoring.summary(db), 60) or s)
    return v


# ---- players -------------------------------------------------------------
@router.get("/players")
def players(q: str = Query(min_length=2, max_length=60), db: Session = Depends(get_db)):
    like = f"%{q.replace('%', '').replace('_', '')}%"
    rows = db.execute(select(PlayerStat.player, func.count(), func.max(PlayerStat.team))
                      .where(PlayerStat.player.ilike(like)).group_by(PlayerStat.player)
                      .order_by(desc(func.count())).limit(20)).all()
    return {"items": [{"player": p, "innings_rows": n, "team": t} for p, n, t in rows]}


@router.get("/players/{name}")
def player(name: str, db: Session = Depends(get_db)):
    rows = db.execute(select(PlayerStat).where(PlayerStat.player == name).order_by(PlayerStat.date)).scalars().all()
    if not rows:
        raise HTTPException(404, "Player not found")
    bat = [r for r in rows if r.kind == "bat"]
    bowl = [r for r in rows if r.kind == "bowl"]
    career = {"batting_innings": len(bat), "runs": sum(r.runs for r in bat), "balls_faced": sum(r.balls for r in bat),
              "dismissals": sum(r.outs for r in bat), "bowling_innings": len(bowl),
              "wickets": sum(r.wickets for r in bowl), "runs_conceded": sum(r.runs_conceded for r in bowl),
              "balls_bowled": sum(r.balls for r in bowl)}
    hist = {"runs": [r.runs for r in bat],
            "strike_rate": [100 * r.runs / r.balls for r in bat if r.balls >= 10],
            "wickets": [r.wickets for r in bowl if r.balls >= 12],
            "economy": [r.runs_conceded / (r.balls / 6) for r in bowl if r.balls >= 12]}
    forecasts, unavailable = {}, {}
    for tgt in TARGETS:
        _, bundle = registry.get_active(db, f"player_{tgt}")
        f = forecast_player(bundle, hist[tgt]) if bundle else None
        if f:
            forecasts[tgt] = f
        else:
            why = "no model passed the evaluation gate" if bundle is None else f"needs >= {MIN_PRIOR} past innings"
            unavailable[tgt] = why
    return {"player": name, "teams": sorted({r.team for r in rows}), "career": career,
            "recent_runs": hist["runs"][-15:], "forecasts": forecasts, "forecasts_unavailable": unavailable,
            "note": "Forecasts are shown only for targets whose models beat a simple-average baseline in testing."}


# ---- tournaments ---------------------------------------------------------
@router.get("/tournaments")
def tournaments():
    return {"items": [{"id": c["id"], "name": c["name"], "is_example": bool(c.get("is_example")),
                       "source": c.get("source")} for c in loader.load_all().values()]}


def _tournament(tid: str) -> dict:
    cfg = loader.load_all().get(tid)
    if not cfg:
        raise HTTPException(404, "Tournament not found")
    return cfg


@router.get("/tournaments/{tid}/standings")
def standings(tid: str):
    cfg = _tournament(tid)
    return {"label": "ACTUAL standings from completed fixtures only (not simulated).",
            "is_example": bool(cfg.get("is_example")), "source": cfg.get("source"),
            "standings": engine.actual_standings(cfg)}


@router.post("/tournaments/{tid}/simulate")
def simulate(tid: str, body: SimIn, db: Session = Depends(get_db)):
    cfg = _tournament(tid)
    vid, _ = registry.get_active(db, "prematch")
    sig = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    key = ("sim", tid, body.n, vid, sig)
    hit = cache.get(key)
    if hit:
        return hit
    res = engine.simulate(cfg, predictor.neutral_prob_fn(db), n=body.n, seed=42)
    res["model_version_id"] = vid
    res["generated_at"] = datetime.now(timezone.utc).isoformat()
    cache.set(key, res, 3600)
    return res
