"""Leakage-safe pre-match features.

Matches are processed in chronological order. For every match the features are
computed from state *before* the match, then the state is updated with the result.
The same RatingState is used for training and for live predictions, so there is
no train/serve skew.
"""
from __future__ import annotations

import math
from collections import defaultdict, deque

import numpy as np
import pandas as pd

FEATURES = [
    "elo_diff", "form5_diff", "form10_diff", "h2h_rate", "h2h_n",
    "exp_diff", "rest_diff", "toss_t1", "toss_bat_t1", "venue_bat_first_rate",
]
ELO_START, ELO_K = 1500.0, 24.0


def elo_expect(diff: float) -> float:
    return 1.0 / (1.0 + 10 ** (-diff / 400.0))


class RatingState:
    def __init__(self) -> None:
        self.elo: dict[str, float] = defaultdict(lambda: ELO_START)
        self.recent: dict[str, deque] = defaultdict(lambda: deque(maxlen=10))
        self.played: dict[str, int] = defaultdict(int)
        self.last_date: dict[str, pd.Timestamp] = {}
        self.h2h: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=10))  # key sorted pair, value: winner names
        self.venue: dict[str, list] = defaultdict(lambda: [0, 0])  # [bat_first_wins, n]

    @staticmethod
    def _form(d: deque, n: int) -> float:
        xs = list(d)[-n:]
        return (sum(xs) + 0.5 * 2) / (len(xs) + 2)  # shrunk towards 0.5

    def features_for(self, t1: str, t2: str, date, venue=None, toss_winner=None,
                     toss_decision=None) -> dict:
        date = pd.Timestamp(date)
        key = tuple(sorted((t1, t2)))
        meets = list(self.h2h[key])
        h2h_rate = (sum(1 for w in meets if w == t1) + 1) / (len(meets) + 2)
        rest = lambda t: min((date - self.last_date[t]).days, 30) if t in self.last_date else 30
        v = self.venue[venue] if venue else [0, 0]
        toss_t1 = 0 if not toss_winner else (1 if toss_winner == t1 else -1)
        toss_bat = 0
        if toss_winner and toss_decision:
            t1_bats = (toss_winner == t1) == (toss_decision == "bat")
            toss_bat = 1 if t1_bats else -1
        return {
            "elo_diff": self.elo[t1] - self.elo[t2],
            "form5_diff": self._form(self.recent[t1], 5) - self._form(self.recent[t2], 5),
            "form10_diff": self._form(self.recent[t1], 10) - self._form(self.recent[t2], 10),
            "h2h_rate": h2h_rate,
            "h2h_n": len(meets),
            "exp_diff": math.log1p(self.played[t1]) - math.log1p(self.played[t2]),
            "rest_diff": rest(t1) - rest(t2),
            "toss_t1": toss_t1,
            "toss_bat_t1": toss_bat,
            "venue_bat_first_rate": (v[0] + 5) / (v[1] + 10),
        }

    def update(self, m: dict) -> None:
        t1, t2, w = m["team1"], m["team2"], m.get("winner")
        date = pd.Timestamp(m["date"])
        if w in (t1, t2):
            exp1 = elo_expect(self.elo[t1] - self.elo[t2])
            s1 = 1.0 if w == t1 else 0.0
            self.elo[t1] += ELO_K * (s1 - exp1)
            self.elo[t2] -= ELO_K * (s1 - exp1)
            self.recent[t1].append(int(w == t1))
            self.recent[t2].append(int(w == t2))
            self.h2h[tuple(sorted((t1, t2)))].append(w)
            if m.get("venue") and m.get("bat_first") in (t1, t2):
                vv = self.venue[m["venue"]]
                vv[0] += int(w == m["bat_first"])
                vv[1] += 1
        for t in (t1, t2):
            self.played[t] += 1
            self.last_date[t] = date


def build_prematch_table(matches: pd.DataFrame) -> tuple[pd.DataFrame, RatingState]:
    """Return (feature table for decisive matches, final RatingState)."""
    df = matches.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "source_id"]).reset_index(drop=True)
    st = RatingState()
    rows = []
    for m in df.to_dict("records"):
        f = st.features_for(m["team1"], m["team2"], m["date"], m.get("venue"),
                            m.get("toss_winner"), m.get("toss_decision"))
        if m.get("winner") in (m["team1"], m["team2"]):
            rows.append({**f, "source_id": m["source_id"], "date": m["date"],
                         "team1": m["team1"], "team2": m["team2"],
                         "y": int(m["winner"] == m["team1"])})
        st.update(m)
    return pd.DataFrame(rows), st
