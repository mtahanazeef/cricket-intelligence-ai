from __future__ import annotations

import pandas as pd
from sqlalchemy.orm import Session

from . import ratings
from .errors import NotFoundError


def teams_table(db: Session, min_matches: int = 1) -> list[dict]:
    st, df = ratings.get_state(db)
    dec = df[df["winner"].notna()]
    out = []
    for t, n in st.played.items():
        if n < min_matches:
            continue
        wins = int((dec["winner"] == t).sum())
        played_dec = int(((dec["team1"] == t) | (dec["team2"] == t)).sum())
        out.append({"team": t, "matches": n, "wins": wins, "decided": played_dec,
                    "win_pct": round(100 * wins / played_dec, 1) if played_dec else None,
                    "elo": round(st.elo[t], 1), "form_last10": list(st.recent[t])})
    return sorted(out, key=lambda r: -r["elo"])


def team_detail(db: Session, team: str) -> dict:
    st, df = ratings.get_state(db)
    if team not in st.played:
        raise NotFoundError(f"Unknown team: {team}")
    mine = df[(df["team1"] == team) | (df["team2"] == team)].copy()
    mine["opponent"] = mine.apply(lambda r: r["team2"] if r["team1"] == team else r["team1"], axis=1)
    dec = mine[mine["winner"].notna()]
    by_opp = dec.groupby("opponent").apply(
        lambda g: pd.Series({"played": len(g), "wins": int((g["winner"] == team).sum())}), include_groups=False)
    by_year = dec.assign(year=dec["date"].dt.year).groupby("year").apply(
        lambda g: pd.Series({"played": len(g), "wins": int((g["winner"] == team).sum())}), include_groups=False)
    return {"team": team, "elo": round(st.elo[team], 1), "matches": st.played[team],
            "by_opponent": [{"opponent": k, **{c: int(v[c]) for c in ("played", "wins")}}
                            for k, v in by_opp.sort_values("played", ascending=False).head(15).iterrows()],
            "by_year": [{"year": int(k), **{c: int(v[c]) for c in ("played", "wins")}} for k, v in by_year.iterrows()]}


def head_to_head(db: Session, a: str, b: str) -> dict:
    st, df = ratings.get_state(db)
    for t in (a, b):
        if t not in st.played:
            raise NotFoundError(f"Unknown team: {t}")
    m = df[((df["team1"] == a) & (df["team2"] == b)) | ((df["team1"] == b) & (df["team2"] == a))]
    dec = m[m["winner"].notna()]
    return {"a": a, "b": b, "played": int(len(dec)), "a_wins": int((dec["winner"] == a).sum()),
            "b_wins": int((dec["winner"] == b).sum()),
            "recent": [{"date": str(r.date.date()), "winner": r.winner, "venue": r.venue}
                       for r in dec.tail(5).iloc[::-1].itertuples()]}


def match_history(db: Session, team: str | None, limit: int, offset: int) -> dict:
    _, df = ratings.get_state(db)
    d = df if not team else df[(df["team1"] == team) | (df["team2"] == team)]
    d = d.sort_values("date", ascending=False)
    page = d.iloc[offset: offset + limit]
    return {"total": int(len(d)), "items": [
        {"source_id": r.source_id, "date": str(r.date.date()), "team1": r.team1, "team2": r.team2,
         "winner": r.winner, "result": r.result, "venue": r.venue, "event": r.event,
         "inn1_total": None if pd.isna(r.inn1_total) else int(r.inn1_total),
         "inn2_total": None if pd.isna(r.inn2_total) else int(r.inn2_total)} for r in page.itertuples()]}
