from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, select, text
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.config import get_settings
from app.db.models import LiveMatch, Match, ModelVersion, PlayerStat, Prediction, SyncLog
from app.db.session import get_db
from app.services import monitoring, registry

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)], include_in_schema=False)
JOBS = {"sync-live", "sync-history", "train", "pipeline"}


class MaintenanceIn(BaseModel):
    action: Literal["prune_sync_logs", "prune_live_matches", "analyze"]
    days: int = Field(default=30, ge=1, le=3650)


class ActivateIn(BaseModel):
    force: bool = False


@router.get("/status")
def status(db: Session = Depends(get_db)):
    s = get_settings()
    db.execute(text("SELECT 1"))
    active = db.execute(select(ModelVersion).where(ModelVersion.status == "active")).scalars().all()
    logs = db.execute(select(SyncLog).order_by(desc(SyncLog.id)).limit(20)).scalars().all()
    return {"environment": s.environment, "database": "ok",
            "counts": {"matches": db.execute(select(func.count()).select_from(Match)).scalar(),
                       "player_rows": db.execute(select(func.count()).select_from(PlayerStat)).scalar(),
                       "predictions": db.execute(select(func.count()).select_from(Prediction)).scalar(),
                       "live_matches": db.execute(select(func.count()).select_from(LiveMatch)).scalar()},
            "active_models": [{"id": m.id, "kind": m.kind, "version": m.version, "algorithm": m.algorithm,
                               "size_kb": m.size_bytes // 1024} for m in active],
            "recent_jobs": [{"id": l.id, "job": l.job, "status": l.status, "started_at": l.started_at.isoformat(),
                             "finished_at": l.finished_at.isoformat() if l.finished_at else None,
                             "detail": l.detail, "error": l.error} for l in logs],
            "monitoring": monitoring.summary(db)}


@router.get("/config")
def config():
    s = get_settings()  # reports presence only - never values
    return {"provider": s.cricket_provider, "api_key_configured": bool(s.cricket_api_key),
            "api_base_host": urlparse(s.cricket_api_base_url).netloc,
            "history_zip_host": urlparse(s.history_zip_url).netloc,
            "allowed_hosts": s.hosts, "cors_origins": s.cors, "rate_limit_per_minute": s.rate_limit_per_minute,
            "note": "Secrets are set only through environment variables on the host, never through this UI."}


@router.get("/models")
def all_models(db: Session = Depends(get_db)):
    rows = db.execute(select(ModelVersion).order_by(desc(ModelVersion.id)).limit(200)).scalars().all()
    return {"models": [{"id": r.id, "kind": r.kind, "version": r.version, "algorithm": r.algorithm,
                        "status": r.status, "created_at": r.created_at.isoformat(), "size_kb": r.size_bytes // 1024,
                        "report": r.report} for r in rows]}


@router.get("/models/compare")
def compare(a: int, b: int, db: Session = Depends(get_db)):
    ra, rb = db.get(ModelVersion, a), db.get(ModelVersion, b)
    if not ra or not rb:
        raise HTTPException(404, "Model version not found")

    def pick(r):
        rep, sel = r.report or {}, (r.report or {}).get("selected")
        c = (rep.get("candidates") or {}).get(sel, {})
        return {"id": r.id, "kind": r.kind, "version": r.version, "algorithm": r.algorithm, "status": r.status,
                "rows": rep.get("rows"), "test_calibrated": c.get("test_calibrated"), "baselines": rep.get("baselines")}
    return {"a": pick(ra), "b": pick(rb),
            "caveat": "Versions trained at different times use different test windows; compare with care."}


@router.post("/models/{version_id}/activate")
def activate(version_id: int, body: ActivateIn, db: Session = Depends(get_db)):
    try:
        row = registry.activate(db, version_id, body.force)
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return {"activated": row.id, "kind": row.kind, "version": row.version}


@router.get("/logs")
def logs(job: str | None = Query(None, max_length=40), limit: int = Query(50, ge=1, le=200),
         db: Session = Depends(get_db)):
    q = select(SyncLog).order_by(desc(SyncLog.id)).limit(limit)
    if job:
        q = q.where(SyncLog.job == job)
    return {"items": [{"id": l.id, "job": l.job, "status": l.status, "started_at": l.started_at.isoformat(),
                       "finished_at": l.finished_at.isoformat() if l.finished_at else None,
                       "detail": l.detail, "error": l.error} for l in db.execute(q).scalars()]}


@router.post("/jobs/{name}", status_code=202)
async def run(name: str, db: Session = Depends(get_db)):
    """Start a job in a separate OS process so the web server is never blocked by training/bulk work."""
    if name not in JOBS:
        raise HTTPException(404, "Unknown job")
    names = ["sync-history", "train"] if name == "pipeline" else [name]
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=60)
    busy = db.execute(select(SyncLog.id).where(SyncLog.job.in_(names), SyncLog.status == "running",
                                               SyncLog.started_at >= cutoff).limit(1)).scalar()
    if busy:
        raise HTTPException(409, "That job is already running")
    await asyncio.create_subprocess_exec(sys.executable, "-m", "app.jobs", name,
                                         stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    return {"started": name, "note": "Poll /api/admin/logs for progress."}


@router.post("/maintenance")
def maintenance(body: MaintenanceIn, db: Session = Depends(get_db)):
    cutoff = datetime.now(timezone.utc) - timedelta(days=body.days)
    if body.action == "prune_sync_logs":
        n = db.execute(delete(SyncLog).where(SyncLog.started_at < cutoff)).rowcount
    elif body.action == "prune_live_matches":
        n = db.execute(delete(LiveMatch).where(LiveMatch.fetched_at < cutoff)).rowcount
    else:
        if db.get_bind().dialect.name != "postgresql":
            raise HTTPException(400, "ANALYZE is only supported on PostgreSQL")
        db.execute(text("ANALYZE")); n = 0
    db.commit()
    return {"action": body.action, "rows_affected": n}
