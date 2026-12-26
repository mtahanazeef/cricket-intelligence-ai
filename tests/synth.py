"""SYNTHETIC Cricsheet-format data generator - for automated tests ONLY. Never used for real results."""
import random
from datetime import date, timedelta

TEAMS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]


def _innings(rng, team, bowler_team, p_run, p_wkt, overs=50, target=None):
    out, runs, wk = [], 0, 0
    for o in range(overs):
        dels = []
        for b in range(6):
            if wk >= 10 or (target and runs >= target):
                break
            r = rng.choices([0, 1, 2, 4, 6], [p_run[0], p_run[1], p_run[2], p_run[3], p_run[4]])[0]
            d = {"batter": f"{team}_b{min(wk, 10)}", "bowler": f"{bowler_team}_w{o % 5}",
                 "non_striker": "x", "runs": {"batter": r, "extras": 0, "total": r}}
            if rng.random() < p_wkt:
                d["wickets"] = [{"player_out": d["batter"], "kind": "bowled"}]; wk += 1
            runs += r; dels.append(d)
        out.append({"over": o, "deliveries": dels})
        if wk >= 10 or (target and runs >= target):
            break
    return {"team": team, "overs": [x for x in out if x["deliveries"]]}, runs


def make_match(rng, a, b, strength, d):
    sa, sb = strength[a], strength[b]
    mk = lambda s: [0.38 - 0.05 * s, 0.38, 0.08, 0.10 + 0.03 * s, 0.03 + 0.015 * s]
    inn1, t1 = _innings(rng, a, b, mk(sa - 0.3 * sb), 0.026 - 0.004 * (sa - sb))
    inn2, t2 = _innings(rng, b, a, mk(sb - 0.3 * sa), 0.026 - 0.004 * (sb - sa), target=t1 + 1)
    inn2["target"] = {"runs": t1 + 1, "overs": 50}
    if t2 > t1: outcome = {"winner": b, "by": {"wickets": 3}}
    elif t2 < t1: outcome = {"winner": a, "by": {"runs": t1 - t2}}
    else: outcome = {"result": "tie"}
    return {"info": {"match_type": "ODI", "gender": "male", "teams": [a, b], "dates": [d.isoformat()],
                     "outcome": outcome, "toss": {"winner": a, "decision": "bat"}, "venue": f"Ground{rng.randint(1, 4)}",
                     "overs": 50, "event": {"name": "Synthetic"}}, "innings": [inn1, inn2]}


def generate(n=700, seed=1):
    rng = random.Random(seed)
    strength = {t: rng.uniform(-1, 1) for t in TEAMS}
    d, out = date(2015, 1, 1), []
    for i in range(n):
        a, b = rng.sample(TEAMS, 2)
        d += timedelta(days=rng.randint(1, 4))
        out.append((f"synth{i}", make_match(rng, a, b, strength, d)))
    return out
