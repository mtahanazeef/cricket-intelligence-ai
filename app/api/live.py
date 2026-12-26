from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import LiveMatch, SyncLog
from app.db.session import get_db, session_scope

router = APIRouter(prefix="/api/live")


def snapshot(db: Session) -> dict:
    s = get_settings()
    now = datetime.now(timezone.utc)
    rows = db.execute(select(LiveMatch).where(LiveMatch.fetched_at >= now - timedelta(days=2))
                      .order_by(LiveMatch.ended, desc(LiveMatch.match_date)).limit(60)).scalars().all()
    last = db.execute(select(SyncLog).where(SyncLog.job == "sync-live").order_by(desc(SyncLog.id)).limit(1)).scalar()
    newest = max((r.fetched_at for r in rows), default=None)
    if newest and newest.tzinfo is None:
        newest = newest.replace(tzinfo=timezone.utc)
    stale = newest is None or (now - newest).total_seconds() > s.live_stale_after_seconds
    return {
        "source": rows[0].provider if rows else s.cricket_provider,
        "last_updated": newest.isoformat() if newest else None,
        "stale": stale,
        "provider_status": (last.status if last else "never-run"),
        "message": ("Live provider unavailable or not recently synced - showing the latest verified cached data."
                    if stale else None),
        "matches": [{"id": r.provider_id, "name": r.name, "type": r.match_type, "status": r.status, "venue": r.venue,
                     "teams": [r.team1, r.team2], "score": r.score, "started": r.started, "ended": r.ended,
                     "prediction": r.prediction, "updated": r.fetched_at.isoformat()} for r in rows]}


@router.get("")
def live(db: Session = Depends(get_db)):
    return snapshot(db)


def _snap():
    with session_scope() as db:
        return snapshot(db)


@router.get("/stream")
async def stream(request: Request):
    """Server-sent events: pushes a snapshot when data changes. Closes after ~5 min; EventSource reconnects."""
    async def gen():
        last_hash = None
        for tick in range(30):
            if await request.is_disconnected():
                return
            snap = await run_in_threadpool(_snap)
            h = hashlib.sha1(json.dumps(snap, sort_keys=True, default=str).encode()).hexdigest()
            if h != last_hash:
                last_hash = h
                yield f"event: snapshot\ndata: {json.dumps(snap, default=str)}\n\n"
            else:
                yield ": keep-alive\n\n"
            await asyncio.sleep(10)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
