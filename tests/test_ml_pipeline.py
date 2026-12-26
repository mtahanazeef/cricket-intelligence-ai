"""Phase 1 tests. Data is SYNTHETIC (tests/synth.py) - these test the code, not cricket reality."""
import numpy as np, pandas as pd, pytest
from tests.synth import generate
from app.ml.cricsheet import parse_match
from app.ml.features import FEATURES, RatingState, build_prematch_table
from app.ml.common import chronological_split, dump_bytes, load_bytes, PlattCalibrator
from app.ml.train import train_prematch, predict_bundle, psi
from app.ml.inplay import build_state_table, train_inplay, predict_inplay
from app.ml.players import train_player_target, forecast_player
from app.ml.explain import explain_row, global_importance
from app.sim.engine import simulate, actual_standings


@pytest.fixture(scope="module")
def parsed():
    return [parse_match(j, sid) for sid, j in generate(900)]


@pytest.fixture(scope="module")
def frames(parsed):
    M = pd.DataFrame([p["match"] for p in parsed])
    return {"matches": M, "states": pd.DataFrame([s for p in parsed for s in p["states"]]),
            "batting": pd.DataFrame([r for p in parsed for r in p["batting"]]),
            "bowling": pd.DataFrame([r for p in parsed for r in p["bowling"]])}


@pytest.fixture(scope="module")
def table(frames):
    return build_prematch_table(frames["matches"])[0]


def test_parser_basics(parsed):
    p = parsed[0]
    m = p["match"]
    assert m["team1"] != m["team2"] and m["inn1_total"] >= 0
    assert p["batting"] and p["bowling"]
    assert sum(r["runs"] for r in p["batting"] if r["innings"] == 1) == m["inn1_total"]
    assert parse_match({"info": {"match_type": "T20", "gender": "male"}}, "x") is None


def test_parser_filters_wrong_gender():
    sid, j = generate(1)[0]
    assert parse_match(j, sid, gender="female") is None


def test_no_leakage_in_prematch_features():
    """Features of a match must not change if its own result changes."""
    rows = [{"source_id": f"s{i}", "date": f"2020-01-{i+1:02d}", "team1": "A", "team2": "B",
             "winner": "A" if i % 2 == 0 else "B", "venue": "V", "bat_first": "A"} for i in range(20)]
    base, _ = build_prematch_table(pd.DataFrame(rows))
    alt = [dict(r) for r in rows]; alt[10]["winner"] = "B" if alt[10]["winner"] == "A" else "A"
    changed, _ = build_prematch_table(pd.DataFrame(alt))
    assert base.iloc[:11][FEATURES].equals(changed.iloc[:11][FEATURES])   # up to and incl. match 10
    assert not base.iloc[11:][FEATURES].equals(changed.iloc[11:][FEATURES])  # later matches do see it


def test_chronological_split_is_ordered(table):
    tr, va, te = chronological_split(table)
    assert tr["date"].max() <= va["date"].min() and va["date"].max() <= te["date"].min()


def test_prematch_training_and_explain(table):
    res = train_prematch(table)
    b, r = res["bundle"], res["report"]
    assert r["selected"] in r["candidates"] and {"logistic_regression", "random_forest"} <= set(r["candidates"])
    for c in r["candidates"].values():
        assert 0 <= c["test_calibrated"]["accuracy"] <= 1
    p = predict_bundle(b, table.tail(50))
    assert ((p > 0) & (p < 1)).all()
    ex = explain_row(b, table.iloc[-1][FEATURES].to_dict())
    assert ex["top"] and abs(ex["top"][0]["contribution"]) >= abs(ex["top"][-1]["contribution"])
    assert global_importance(b)["items"]
    b2 = load_bytes(dump_bytes(b))
    assert np.allclose(predict_bundle(b2, table.tail(5)), predict_bundle(b, table.tail(5)))
    print("synthetic test metrics:", r["candidates"][r["selected"]]["test_calibrated"])


def test_promotion_blocks_worse_candidate(table):
    first = train_prematch(table)
    # an "active" model that is the same as the candidate can't be beaten by the 0.002 margin
    again = train_prematch(table, active_bundle=first["bundle"])
    assert again["promote"] is False
    assert any("not better than active" in x for x in again["promote_reasons"])


def test_too_little_data_raises(table):
    with pytest.raises(ValueError):
        train_prematch(table.head(50))


def test_inplay(frames, table):
    st = build_state_table(frames["states"], table)
    assert {"y", "innings"} <= set(st.columns)
    for inn in (1, 2):
        r = train_inplay(st, inn, min_rows=500)
        assert r["report"]["rows"]["test"] > 0
    b2 = train_inplay(st, 2, min_rows=500)["bundle"]
    easy = {"runs": 200, "wickets": 1, "balls": 240, "target": 210, "last5_runs": 40, "last5_overs": 5}
    hard = {"runs": 100, "wickets": 8, "balls": 240, "target": 250, "last5_runs": 15, "last5_overs": 5}
    pe = predict_inplay(b2, easy, team_a_batting=True)["team_a_win"]
    ph = predict_inplay(b2, hard, team_a_batting=True)["team_a_win"]
    assert pe > ph and pe > 0.5
    out = predict_inplay(b2, easy, team_a_batting=False)
    assert abs(out["team_a_win"] + out["team_b_win"] - 1) < 1e-9 and out["tie"] is None


def test_players(frames):
    for tgt, rows in (("runs", frames["batting"]), ("wickets", frames["bowling"])):
        r = train_player_target(rows, tgt)
        assert "exposed" in r["report"]
        if r["bundle"]:
            assert forecast_player(r["bundle"], [10] * 12)["expected"] >= 0
    assert forecast_player(None, [1] * 20) is None


def test_simulation_probabilities():
    teams = ["T1", "T2", "T3", "T4", "T5"]
    fx = [{"id": f"{a}{b}", "group": "A", "team_a": a, "team_b": b, "status": "scheduled"}
          for i, a in enumerate(teams) for b in teams[i + 1:]]
    cfg = {"id": "t", "groups": {"A": teams}, "fixtures": fx,
           "knockout": {"semifinals": [["A1", "A4"], ["A2", "A3"]]}}
    strength = {"T1": 2.0, "T2": 1.0, "T3": 0.0, "T4": -1.0, "T5": -2.0}
    pf = lambda a, b: 1 / (1 + np.exp(-(strength[a] - strength[b])))
    r = simulate(cfg, pf, n=4000, seed=1)
    res = {x["team"]: x for x in r["simulated_probabilities"]}
    assert abs(sum(x["champion"] for x in res.values()) - 1) < 1e-9
    assert abs(sum(x["final"] for x in res.values()) - 2) < 1e-9
    assert abs(sum(x["qualification"] for x in res.values()) - 4) < 1e-9
    assert res["T1"]["champion"] > res["T5"]["champion"] and res["T1"]["qualification"] > 0.9
    assert "SIMULATED" in r["label"]


def test_simulation_respects_completed_results():
    teams = ["X", "Y", "Z", "W"]
    fx = [{"id": "1", "group": "A", "team_a": "X", "team_b": "Y", "status": "completed", "winner": "Y"},
          {"id": "2", "group": "A", "team_a": "Z", "team_b": "W", "status": "completed", "winner": "no_result"}]
    cfg = {"groups": {"A": teams}, "fixtures": fx, "knockout": {"semifinals": [["A1", "A4"], ["A2", "A3"]]}}
    st = actual_standings(cfg)["A"]
    assert st[0]["team"] == "Y" and st[0]["points"] == 2
    assert {r["team"]: r["points"] for r in st}["Z"] == 1
    r = simulate(cfg, lambda a, b: 0.5, n=500, seed=2)
    assert r["simulated_fixtures"] == 0
    assert {x["team"]: x for x in r["simulated_probabilities"]}["Y"]["expected_points"] == 2.0


def test_psi_zero_for_same_distribution():
    x = np.random.default_rng(0).normal(size=5000)
    edges = np.quantile(x, np.linspace(0, 1, 11))
    assert psi(edges, 10, x) < 0.01
    assert psi(edges, 10, x + 2) > 0.25
