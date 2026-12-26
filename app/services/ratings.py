"""Current team-rating state (Elo, form, head-to-head ...) rebuilt from the matches table and cached."""
from __future__ import annotations

import threading
import time

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Match
from app.ml.features import RatingState

_lock = threading.Lock()
_state: tuple[float, RatingState, pd.DataFrame] | None = None
TTL = 600


def invalidate():
    global _state
    with _lock:
        _state = None


def matches_frame(db: Session) -> pd.DataFrame:
    rows = db.execute(select(Match.source_id, Match.date, Match.team1, Match.team2, Match.winner, Match.result,
                             Match.venue, Match.bat_first, Match.toss_winner, Match.toss_decision,
                             Match.event, Match.inn1_total, Match.inn2_total)
                      .order_by(Match.date, Match.source_id)).all()
    cols = ["source_id", "date", "team1", "team2", "winner", "result", "venue", "bat_first", "toss_winner",
            "toss_decision", "event", "inn1_total", "inn2_total"]
    df = pd.DataFrame(rows, columns=cols)
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_state(db: Session) -> tuple[RatingState, pd.DataFrame]:
    global _state
    with _lock:
        if _state and time.monotonic() - _state[0] < TTL:
            return _state[1], _state[2]
    df = matches_frame(db)
    st = RatingState()
    for m in df.to_dict("records"):
        st.update(m)
    with _lock:
        _state = (time.monotonic(), st, df)
    return st, df
