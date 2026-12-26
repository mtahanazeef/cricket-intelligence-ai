"""Monte Carlo tournament simulator (group/league stage -> semi-finals -> final).

Tournament config (JSON) - fixtures are supplied by the user/provider, never invented:
{
  "id": "...", "name": "...", "is_example": false, "source": "where fixtures came from",
  "points": {"win": 2, "tie": 1, "no_result": 1},
  "groups": {"A": ["Team1", ...]},
  "fixtures": [{"id": "m1", "group": "A", "team_a": "..", "team_b": "..", "date": "YYYY-MM-DD",
                "status": "completed"|"scheduled", "winner": "Team1"|"tie"|"no_result"|null,
                "nrr_margin": 0.0 (optional, runs/over advantage for the winner)}],
  "knockout": {"semifinals": [["A1","B2"],["B1","A2"]]}   # seeds = group letter + final rank
}

Notes (documented limitations):
 * Net run rate is approximated with a random margin draw because only win probabilities are modelled.
 * Simulated matches are decisive (ties/no-results are not simulated); completed ones use actual results.
 * Qualification == reaching the knockout stage; for semi-final-first formats it equals semi-final probability.
"""
from __future__ import annotations

from typing import Callable

import numpy as np


def _points(cfg):
    p = cfg.get("points", {})
    return p.get("win", 2), p.get("tie", 1), p.get("no_result", 1)


def actual_standings(cfg: dict) -> dict:
    """Real standings from completed fixtures only (no simulation)."""
    pw, pt, pn = _points(cfg)
    out = {}
    for g, teams in cfg["groups"].items():
        t = {x: {"team": x, "played": 0, "won": 0, "lost": 0, "tied": 0, "no_result": 0, "points": 0, "nrr_proxy": 0.0}
             for x in teams}
        for f in cfg["fixtures"]:
            if f.get("group") != g or f.get("status") != "completed":
                continue
            a, b, w = f["team_a"], f["team_b"], f.get("winner")
            for x in (a, b):
                t[x]["played"] += 1
            if w == "tie":
                for x in (a, b):
                    t[x]["tied"] += 1; t[x]["points"] += pt
            elif w == "no_result":
                for x in (a, b):
                    t[x]["no_result"] += 1; t[x]["points"] += pn
            elif w in (a, b):
                l = b if w == a else a
                t[w]["won"] += 1; t[w]["points"] += pw; t[l]["lost"] += 1
                t[w]["nrr_proxy"] += f.get("nrr_margin", 0.0); t[l]["nrr_proxy"] -= f.get("nrr_margin", 0.0)
        out[g] = sorted(t.values(), key=lambda r: (-r["points"], -r["won"], -r["nrr_proxy"], r["team"]))
    return out


def simulate(cfg: dict, prob_fn: Callable[[str, str], float], n: int = 10000, seed: int | None = 42) -> dict:
    """prob_fn(a, b) -> P(a beats b) at a neutral venue. Returns per-team probabilities."""
    rng = np.random.default_rng(seed)
    pw, pt, pn = _points(cfg)
    teams = [t for g in cfg["groups"].values() for t in g]
    idx = {t: i for i, t in enumerate(teams)}
    T = len(teams)
    pts = np.zeros((n, T)); wins = np.zeros((n, T)); nrr = np.zeros((n, T))
    n_sim_matches = 0
    for f in cfg["fixtures"]:
        a, b = idx[f["team_a"]], idx[f["team_b"]]
        if f.get("status") == "completed":
            w = f.get("winner")
            if w == "tie":
                pts[:, a] += pt; pts[:, b] += pt
            elif w == "no_result":
                pts[:, a] += pn; pts[:, b] += pn
            else:
                wi, li = (a, b) if w == f["team_a"] else (b, a)
                pts[:, wi] += pw; wins[:, wi] += 1
                nrr[:, wi] += f.get("nrr_margin", 0.0); nrr[:, li] -= f.get("nrr_margin", 0.0)
        else:
            p = float(np.clip(prob_fn(f["team_a"], f["team_b"]), 0.01, 0.99))
            a_wins = rng.random(n) < p
            margin = np.abs(rng.normal(0.0, 0.6, n)) + 0.05  # approximate runs/over advantage
            pts[:, a] += np.where(a_wins, pw, 0); pts[:, b] += np.where(a_wins, 0, pw)
            wins[:, a] += a_wins; wins[:, b] += ~a_wins
            nrr[:, a] += np.where(a_wins, margin, -margin); nrr[:, b] += np.where(a_wins, -margin, margin)
            n_sim_matches += 1

    key = pts * 1e4 + wins * 1e2 + np.clip(nrr, -40, 40) + rng.random((n, T)) * 1e-6
    seeds: dict[str, np.ndarray] = {}
    for g, gt in cfg["groups"].items():
        gi = np.array([idx[t] for t in gt])
        order = np.argsort(-key[:, gi], axis=1)
        for rank in range(len(gt)):
            seeds[f"{g}{rank + 1}"] = gi[order[:, rank]]

    counts = {k: np.zeros(T) for k in ("qualification", "semifinal", "final", "champion")}
    ko = cfg.get("knockout", {}).get("semifinals")
    pcache: dict[tuple, float] = {}

    def p_ab(a, b):
        k = (a, b)
        if k not in pcache:
            pcache[k] = float(np.clip(prob_fn(teams[a], teams[b]), 0.01, 0.99))
        return pcache[k]

    def play(ta: np.ndarray, tb: np.ndarray) -> np.ndarray:
        pa = np.array([p_ab(int(x), int(y)) for x, y in zip(ta, tb)]) if len(ta) < 50 else \
            _vector_p(ta, tb, p_ab, T)
        return np.where(rng.random(len(ta)) < pa, ta, tb)

    if ko:
        winners = []
        for s1, s2 in ko:
            ta, tb = seeds[s1], seeds[s2]
            for arr in (ta, tb):
                np.add.at(counts["qualification"], arr, 1); np.add.at(counts["semifinal"], arr, 1)
            winners.append(play(ta, tb))
        if len(winners) == 2:
            for arr in winners:
                np.add.at(counts["final"], arr, 1)
            champ = play(winners[0], winners[1])
            np.add.at(counts["champion"], champ, 1)

    results = []
    for t in teams:
        i = idx[t]
        results.append({"team": t, **{k: float(v[i] / n) for k, v in counts.items()},
                        "expected_points": float(pts[:, i].mean())})
    results.sort(key=lambda r: (-r["champion"], -r["final"], -r["qualification"]))
    return {"simulated_probabilities": results, "n_simulations": n, "seed": seed,
            "simulated_fixtures": n_sim_matches, "tournament_id": cfg.get("id"),
            "is_example": bool(cfg.get("is_example")),
            "label": "SIMULATED probabilities - not actual results. Completed fixtures use real results; "
                     "remaining fixtures are sampled from model win probabilities.",
            "actual_standings": actual_standings(cfg)}


def _vector_p(ta, tb, p_ab, T):
    table = np.zeros((T, T))
    for a in range(T):
        for b in range(T):
            if a != b:
                table[a, b] = p_ab(a, b)
    return table[ta, tb]
