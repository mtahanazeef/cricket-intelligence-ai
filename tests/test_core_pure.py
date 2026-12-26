"""Tests that need no web/DB packages."""
import time
import pytest
from app.core.ratelimit import SlidingWindowLimiter, TTLCache
from app.providers.cricapi import parse_current_matches
from app.providers.base import ProviderError
from app.sim.loader import load_all, validate_config
from app.sim.engine import simulate


def payload(rows, status="success"):
    return {"status": status, "data": rows, "info": {"hitsToday": 10, "hitsLimit": 100}}


GOOD = {"id": "abc", "name": "India vs Australia, 1st ODI", "matchType": "odi", "status": "Live",
        "venue": "X", "teams": ["India", "Australia"], "matchStarted": True, "matchEnded": False,
        "dateTimeGMT": "2026-01-01T09:00:00",
        "score": [{"r": 280, "w": 7, "o": 50, "inning": "India Inning 1"},
                  {"r": 120, "w": 2, "o": 20.3, "inning": "Australia Inning 1"}]}


def test_parse_valid_and_rejects_bad_rows():
    bad_wk = {**GOOD, "id": "bad1", "score": [{"r": 10, "w": 11, "o": 5, "inning": "India Inning 1"}]}
    no_id = {k: v for k, v in GOOD.items() if k != "id"}
    ms, meta = parse_current_matches(payload([GOOD, bad_wk, no_id, "junk"]))
    assert len(ms) == 1 and meta["rejected"] == 3 and meta["hits_limit"] == 100
    m = ms[0]
    assert m.score[1].team == "Australia" and m.score[1].overs == 20.3 and m.match_type == "odi"


def test_parse_failure_status_raises_without_secrets():
    with pytest.raises(ProviderError) as e:
        parse_current_matches({"status": "failure", "reason": "Invalid API key"})
    assert "apikey" not in str(e.value).lower()


def test_limiter_and_cache():
    lim = SlidingWindowLimiter(3, 0.2)
    assert [lim.allow("a") for _ in range(4)] == [True, True, True, False]
    assert lim.allow("b")
    time.sleep(0.25)
    assert lim.allow("a") and lim.count("a") == 1
    c = TTLCache()
    c.set("k", 1, 0.1); assert c.get("k") == 1
    time.sleep(0.15); assert c.get("k") is None


def test_example_tournament_loads_and_simulates():
    cfgs = load_all()
    cfg = cfgs["example-league"]
    assert cfg["is_example"] is True
    r = simulate(cfg, lambda a, b: 0.5, n=2000, seed=3)
    assert abs(sum(x["champion"] for x in r["simulated_probabilities"]) - 1) < 1e-9
    assert r["is_example"] is True


def test_config_validation():
    with pytest.raises(ValueError):
        validate_config({"id": "x", "name": "x", "groups": {"A": ["T1", "T2"]},
                         "fixtures": [{"id": "1", "team_a": "T1", "team_b": "ZZ"}]})
    with pytest.raises(ValueError):
        validate_config({"id": "x", "name": "x", "groups": {"A": ["T1", "T2"]},
                         "fixtures": [{"id": "1", "team_a": "T1", "team_b": "T2", "status": "completed"}]})


def test_host_matching():
    from app.core.hosts import host_ok
    allowed = ["example.com", "*.onrender.com", "localhost"]
    assert host_ok("example.com", allowed) and host_ok("localhost:8000", allowed)
    assert host_ok("my-app.onrender.com", allowed) and host_ok("ONRENDER.com".replace("ONRENDER", "x.onrender"), allowed)
    assert not host_ok("evil.com", allowed) and not host_ok("example.com.evil.com", allowed) and not host_ok(None, allowed)
    assert host_ok("anything", ["*"])
