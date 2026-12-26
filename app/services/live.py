"""Live match sync + in-play inference. Runs in the sync job / worker, never in a web request."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LiveMatch, SyncLog
from app.ml.inplay import predict_inplay
from app.providers.base import LiveMatchData, ProviderRateLimited
from . import ratings, registry


def _balls(overs: float) -> int:
    whole = int(overs)
    return whole * 6 + min(int(round((overs - whole) * 10)), 5)


def predict_live(db: Session, m: LiveMatchData) -> dict | None:
    """In-play probabilities for an ODI in progress, or None with a reason in the dict."""
    if m.match_type != "odi":
        return {"available": False, "reason": "In-play model is trained on ODIs only."}
    if not m.started or m.ended or not m.score or len(m.teams) != 2:
        return {"available": False, "reason": "Match is not in progress."}
    inn = len(m.score)
    cur = m.score[-1]
    if inn > 2:
        return {"available": False, "reason": "Super over / unsupported state."}
    if cur.team not in m.teams:
        return {"available": False, "reason": "Could not match the batting team name."}
    balls = _balls(cur.overs)
    if inn == 1 and (balls >= 300 or cur.wickets >= 10):
        return {"available": False, "reason": "First innings complete; waiting for the chase."}
    kind = f"inplay_{inn}"
    vid, bundle = registry.get_active(db, kind)
    if bundle is None:
        return {"available": False, "reason": f"No active {kind} model."}
    a_bats = cur.team == m.teams[0]
    st, _ = ratings.get_state(db)
    known = all(t in st.played for t in m.teams)
    elo_diff = (st.elo[m.teams[0]] - st.elo[m.teams[1]]) if known else 0.0
    state = {"runs": cur.runs, "wickets": cur.wickets, "balls": balls,
             "last5_runs": 6 * cur.runs / max(balls, 1) * 5 if balls else 0, "last5_overs": 5}  # trend proxy
    if inn == 2:
        state["target"] = m.score[0].runs + 1
    res = predict_inplay(bundle, state, a_bats, elo_diff)
    return {"available": True, "team_a": m.teams[0], "team_b": m.teams[1], **res, "model_version_id": vid,
            "limitations": ["Recent scoring trend approximated from the current run rate (no ball-by-ball feed wired).",
                            "Assumes a full 50-over match (no DLS)."] + ([] if known else
                            ["A team is not in the historical data; rating difference set to 0."])}


def _budget_exhausted(db: Session, reserve: int) -> bool:
    last = db.execute(select(SyncLog).where(SyncLog.job == "sync-live", SyncLog.status == "success")
                      .order_by(SyncLog.id.desc()).limit(1)).scalar()
    if not last or not last.finished_at:
        return False
    d = last.detail or {}
    hl, ht = d.get("hits_limit"), d.get("hits_today")
    same_day = last.finished_at.astimezone(timezone.utc).date() == datetime.now(timezone.utc).date()
    return bool(hl and ht is not None and same_day and ht >= hl - reserve)


def sync_live(db: Session, provider, reserve: int = 5) -> dict:
    if _budget_exhausted(db, reserve):
        return {"skipped": "provider daily request budget nearly exhausted"}
    try:
        matches, meta = provider.fetch_live_matches()
    except ProviderRateLimited:
        return {"skipped": "provider rate limited; cached data retained"}
    now = datetime.now(timezone.utc)
    n_pred = 0
    for m in matches:
        row = db.execute(select(LiveMatch).where(LiveMatch.provider_id == m.provider_id)).scalar()
        if row is None:
            row = LiveMatch(provider_id=m.provider_id, provider=provider.name, name=m.name)
            db.add(row)
        row.name, row.match_type, row.status, row.venue = m.name, m.match_type, m.status, m.venue
        row.team1, row.team2 = (m.teams + [None, None])[:2]
        row.score = [{"inning": s.inning, "team": s.team, "runs": s.runs, "wickets": s.wickets, "overs": s.overs}
                     for s in m.score]
        row.started, row.ended, row.match_date, row.fetched_at = m.started, m.ended, m.date_time_gmt, now
        pred = predict_live(db, m)
        if pred and pred.get("available"):
            pred["predicted_at"] = now.isoformat()
            n_pred += 1
        row.prediction = pred
    db.flush()
    return {"matches": len(matches), "predictions": n_pred, "rejected_rows": meta.get("rejected", 0),
            "hits_today": meta.get("hits_today"), "hits_limit": meta.get("hits_limit")}
