"""Historical data ingestion: validate -> de-duplicate -> insert -> resolve outcomes -> retrain check."""
from __future__ import annotations

import json
import logging
import tempfile
import urllib.request
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.db.models import Match, ModelVersion, PlayerStat, Prediction, PredictionOutcome
from app.ml.cricsheet import parse_match
from app.services import ratings

log = logging.getLogger(__name__)
CHUNK = 2000


def validate_match(m: dict) -> str | None:
    """Return a reason string if the record is invalid, else None."""
    try:
        datetime.strptime(m["date"], "%Y-%m-%d")
    except (KeyError, ValueError, TypeError):
        return "bad date"
    if not m.get("team1") or not m.get("team2") or m["team1"] == m["team2"]:
        return "bad teams"
    if m.get("winner") not in (None, m["team1"], m["team2"]):
        return "winner not a participant"
    if (m.get("inn1_total") or 0) < 0 or (m.get("inn2_total") or 0) < 0:
        return "negative total"
    return None


def _player_rows(parsed: dict) -> list[dict]:
    rows = []
    for b in parsed["batting"]:
        rows.append({"source_id": b["source_id"], "date": date.fromisoformat(b["date"]), "player": b["player"],
                     "team": b["team"], "opponent": b["opponent"], "kind": "bat", "innings": b["innings"],
                     "runs": b["runs"], "balls": b["balls"], "outs": b["out"]})
    for w in parsed["bowling"]:
        rows.append({"source_id": w["source_id"], "date": date.fromisoformat(w["date"]), "player": w["player"],
                     "team": w["team"], "opponent": w["opponent"], "kind": "bowl", "innings": w["innings"],
                     "wickets": w["wickets"], "runs_conceded": w["runs_conceded"], "balls": w["balls"]})
    return rows


def _match_row(m: dict) -> dict:
    keys = ["source_id", "team1", "team2", "winner", "result", "toss_winner", "toss_decision", "bat_first",
            "venue", "event", "overs", "inn1_total", "inn2_total", "reduced_overs"]
    d = {k: m.get(k) for k in keys}
    d["date"] = date.fromisoformat(m["date"])
    d["reduced_overs"] = bool(m.get("reduced_overs"))
    return d


def _bulk(db: Session, model, rows: list[dict]):
    for i in range(0, len(rows), CHUNK):
        db.execute(insert(model), rows[i:i + CHUNK])


def ingest_zip(db: Session, zip_path: str, gender: str = "male") -> dict:
    existing = set(db.execute(select(Match.source_id)).scalars())
    stats = {"inserted": 0, "duplicates": 0, "invalid": 0, "filtered": 0}
    mrows, prows = [], []
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if not name.endswith(".json"):
                continue
            sid = Path(name).stem
            if sid in existing:
                stats["duplicates"] += 1
                continue
            try:
                parsed = parse_match(json.loads(z.read(name)), sid, gender=gender)
            except (KeyError, ValueError, TypeError):
                stats["invalid"] += 1
                continue
            if parsed is None:
                stats["filtered"] += 1
                continue
            if validate_match(parsed["match"]):
                stats["invalid"] += 1
                continue
            existing.add(sid)
            mrows.append(_match_row(parsed["match"]))
            prows += _player_rows(parsed)
            stats["inserted"] += 1
    _bulk(db, Match, mrows)
    _bulk(db, PlayerStat, prows)
    db.flush()
    return stats


def load_processed_csv(db: Session, folder: str = "data/processed") -> dict:
    """One-off bulk load of the CSVs produced by scripts/build_dataset.py (best way to do the first load)."""
    d = Path(folder)
    m = pd.read_csv(d / "matches.csv").drop_duplicates("source_id")
    m["source_id"] = m["source_id"].astype(str)
    existing = set(db.execute(select(Match.source_id)).scalars())
    m = m[~m["source_id"].isin(existing)]
    rows, bad = [], 0
    for r in m.astype(object).where(m.notna(), None).to_dict("records"):
        if validate_match(r):
            bad += 1
            continue
        rows.append(_match_row(r))
    ok_ids = {r["source_id"] for r in rows}
    _bulk(db, Match, rows)
    prows = []
    for fn, kind in (("batting.csv", "bat"), ("bowling.csv", "bowl")):
        df = pd.read_csv(d / fn)
        df["source_id"] = df["source_id"].astype(str)
        for r in df[df["source_id"].isin(ok_ids)].to_dict("records"):
            base = {"source_id": r["source_id"], "date": date.fromisoformat(str(r["date"])), "player": r["player"],
                    "team": r["team"], "opponent": r["opponent"], "kind": kind, "innings": int(r["innings"]),
                    "balls": int(r["balls"])}
            if kind == "bat":
                base.update(runs=int(r["runs"]), outs=int(r["out"]))
            else:
                base.update(wickets=int(r["wickets"]), runs_conceded=int(r["runs_conceded"]))
            prows.append(base)
    _bulk(db, PlayerStat, prows)
    db.flush()
    ratings.invalidate()
    return {"matches_inserted": len(rows), "invalid": bad, "player_rows": len(prows)}


def download_zip(url: str) -> str:
    dest = Path(tempfile.mkdtemp()) / "history.zip"
    req = urllib.request.Request(url, headers={"User-Agent": "cricket-intelligence-ai/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:  # noqa: S310 (configured URL)
        f.write(r.read())
    return str(dest)


def resolve_outcomes(db: Session, limit: int = 2000) -> int:
    """Attach real results to stored predictions (predictions themselves are never modified)."""
    import math
    resolved = 0
    done = select(PredictionOutcome.prediction_id)
    preds = db.execute(select(Prediction).where(Prediction.kind == "prematch", Prediction.match_date.is_not(None),
                                                Prediction.id.not_in(done)).limit(limit)).scalars().all()
    for p in preds:
        lo, hi = date.fromordinal(p.match_date.toordinal() - 1), date.fromordinal(p.match_date.toordinal() + 1)
        m = db.execute(select(Match).where(Match.winner.is_not(None), Match.date >= lo, Match.date <= hi,
                                           ((Match.team1 == p.team_a) & (Match.team2 == p.team_b)) |
                                           ((Match.team1 == p.team_b) & (Match.team2 == p.team_a))).limit(1)).scalar()
        if not m:
            continue
        y = 1.0 if m.winner == p.team_a else 0.0
        pr = min(max(p.prob_a, 1e-6), 1 - 1e-6)
        db.add(PredictionOutcome(prediction_id=p.id, winner=m.winner, source_id=m.source_id,
                                 correct=(pr >= 0.5) == (y == 1.0), brier=(pr - y) ** 2,
                                 log_loss=-(y * math.log(pr) + (1 - y) * math.log(1 - pr))))
        resolved += 1
    db.flush()
    return resolved


def retrain_recommended(db: Session, min_new: int) -> dict:
    decisive = db.execute(select(func.count()).select_from(Match).where(Match.winner.is_not(None))).scalar() or 0
    last = db.execute(select(ModelVersion).where(ModelVersion.kind == "prematch")
                      .order_by(ModelVersion.id.desc()).limit(1)).scalar()
    if not last:
        return {"recommended": decisive >= 300, "new_matches": decisive, "reason": "no model yet"}
    r = (last.report or {}).get("rows", {})
    trained_on = sum(r.values()) if r else 0
    new = decisive - trained_on
    return {"recommended": new >= min_new, "new_matches": new, "threshold": min_new}


def sync_history(db: Session, url: str, min_new: int, zip_path: str | None = None) -> dict:
    path = zip_path or download_zip(url)
    stats = ingest_zip(db, path)
    ratings.invalidate()
    stats["outcomes_resolved"] = resolve_outcomes(db)
    stats["retrain"] = retrain_recommended(db, min_new)
    return stats
