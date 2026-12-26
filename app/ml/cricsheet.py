"""Parse Cricsheet ball-by-ball JSON (https://cricsheet.org) into flat records.

One input JSON dict -> (match record, player-innings rows, over-end state rows).
Pure Python, no web/DB dependencies, so it can run in training jobs and tests.
"""
from __future__ import annotations

from typing import Any

NON_BOWLER_WICKETS = {"run out", "retired hurt", "retired out", "obstructing the field"}


def _legal(delivery: dict) -> bool:
    extras = delivery.get("extras", {})
    return "wides" not in extras and "noballs" not in extras


def parse_match(data: dict[str, Any], source_id: str, gender: str | None = "male",
                match_type: str = "ODI") -> dict | None:
    """Return {'match':…, 'batting':[…], 'bowling':[…], 'states':[…]} or None if filtered/invalid."""
    info = data.get("info", {})
    if match_type and info.get("match_type") != match_type:
        return None
    if gender and info.get("gender") != gender:
        return None
    teams = info.get("teams") or []
    dates = info.get("dates") or []
    innings = data.get("innings") or []
    if len(teams) != 2 or not dates or not innings:
        return None

    outcome = info.get("outcome", {})
    winner = outcome.get("winner")
    if winner in teams:
        result = "win"
    elif outcome.get("result") == "tie" or outcome.get("eliminator") or outcome.get("bowl_out"):
        result, winner = "tie", None
    else:
        result, winner = "no result", None

    toss = info.get("toss", {})
    bat_first = innings[0].get("team")
    overs_limit = info.get("overs") or 50
    match = {
        "source_id": str(source_id),
        "date": dates[0],
        "team1": teams[0],
        "team2": teams[1],
        "winner": winner,
        "result": result,
        "toss_winner": toss.get("winner"),
        "toss_decision": toss.get("decision"),
        "bat_first": bat_first,
        "venue": info.get("venue"),
        "event": (info.get("event") or {}).get("name"),
        "overs": overs_limit,
        "gender": info.get("gender"),
    }

    batting: dict[tuple, dict] = {}
    bowling: dict[tuple, dict] = {}
    states: list[dict] = []
    totals: list[int] = []
    reduced = overs_limit != 50

    for idx, inn in enumerate(innings[:2], start=1):
        bteam = inn.get("team")
        oteam = teams[1] if bteam == teams[0] else teams[0]
        target = inn.get("target") or {}
        if target.get("overs") and float(target["overs"]) != float(overs_limit):
            reduced = True
        runs = wkts = balls = 0
        over_runs: list[int] = []
        for ov in inn.get("overs", []):
            this_over = 0
            for d in ov.get("deliveries", []):
                rt = d["runs"]["total"]
                runs += rt
                this_over += rt
                legal = _legal(d)
                if legal:
                    balls += 1
                ex = d.get("extras", {})
                # batting
                b = batting.setdefault((d["batter"], idx), {
                    "player": d["batter"], "source_id": str(source_id), "date": dates[0],
                    "team": bteam, "opponent": oteam, "innings": idx,
                    "runs": 0, "balls": 0, "out": 0})
                b["runs"] += d["runs"]["batter"]
                if "wides" not in ex:
                    b["balls"] += 1
                # bowling
                w = bowling.setdefault((d["bowler"], idx), {
                    "player": d["bowler"], "source_id": str(source_id), "date": dates[0],
                    "team": oteam, "opponent": bteam, "innings": idx,
                    "wickets": 0, "runs_conceded": 0, "balls": 0})
                w["runs_conceded"] += rt - ex.get("byes", 0) - ex.get("legbyes", 0)
                if legal:
                    w["balls"] += 1
                for wk in d.get("wickets", []):
                    wkts += 1
                    po = batting.setdefault((wk["player_out"], idx), {
                        "player": wk["player_out"], "source_id": str(source_id), "date": dates[0],
                        "team": bteam, "opponent": oteam, "innings": idx,
                        "runs": 0, "balls": 0, "out": 0})
                    po["out"] = 1
                    if wk.get("kind") not in NON_BOWLER_WICKETS:
                        w["wickets"] += 1
            over_runs.append(this_over)
            if balls % 6 == 0 and balls > 0 and not reduced:
                states.append({
                    "source_id": str(source_id), "date": dates[0], "innings": idx,
                    "batting_team": bteam, "bowling_team": oteam,
                    "runs": runs, "wickets": wkts, "balls": balls,
                    "last5_runs": sum(over_runs[-5:]), "last5_overs": min(5, len(over_runs)),
                    "target": None,  # filled below for innings 2
                    "match_overs": overs_limit,
                })
                states[-1]["_inn"] = idx
        totals.append(runs)

    # fill chase targets (innings-1 total + 1), unless a DLS target was recorded
    if len(innings) >= 2:
        t = (innings[1].get("target") or {}).get("runs", totals[0] + 1)
        for s in states:
            if s["innings"] == 2:
                s["target"] = t
    for s in states:
        s.pop("_inn", None)
        s["batting_won"] = None if winner is None else int(winner == s["batting_team"])
    if winner is None or reduced:
        states = []

    match["inn1_total"] = totals[0] if totals else None
    match["inn2_total"] = totals[1] if len(totals) > 1 else None
    match["reduced_overs"] = bool(reduced)
    return {"match": match, "batting": list(batting.values()),
            "bowling": [x for x in bowling.values()], "states": states}
