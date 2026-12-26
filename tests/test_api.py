"""API integration tests. Skipped automatically if fastapi/sqlalchemy are not installed.
NOT RUN in the authoring sandbox (packages unavailable) - run them on your PC: python -m pytest -q"""
import os
import pytest

pytest.importorskip("fastapi"); pytest.importorskip("sqlalchemy"); pytest.importorskip("httpx")

import json, zipfile
from fastapi.testclient import TestClient
from tests.synth import generate


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from app.db.models import Base
    from app.db.session import get_engine, session_scope
    from app.main import app
    Base.metadata.create_all(get_engine())
    zp = tmp_path_factory.mktemp("z") / "h.zip"
    with zipfile.ZipFile(zp, "w") as z:
        for sid, j in generate(700):
            z.writestr(f"{sid}.json", json.dumps(j))
    from app.pipeline.ingest import ingest_zip
    from app.pipeline.training import train_from_db
    with session_scope() as db:
        stats = ingest_zip(db, str(zp))
        assert stats["inserted"] > 600
    with session_scope() as db:
        train_from_db(db)
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_teams_and_predict(client):
    t = client.get("/api/teams?min_matches=1").json()
    assert len(t) >= 6
    r = client.post("/api/predict", json={"team_a": "Alpha", "team_b": "Bravo"})
    assert r.status_code in (200, 503)  # 503 if the synthetic model failed promotion rules
    if r.status_code == 200:
        j = r.json()
        assert abs(j["prob_a"] + j["prob_b"] - 1) < 1e-9 and j["prediction_id"]
        h = client.get("/api/predictions").json()
        assert h["total"] >= 1


def test_validation_and_unknown_team(client):
    assert client.post("/api/predict", json={"team_a": "A", "team_b": "Bravo"}).status_code == 422
    assert client.post("/api/predict", json={"team_a": "Nowhere FC", "team_b": "Bravo"}).status_code in (404, 503)


def test_admin_auth(client):
    assert client.get("/api/admin/status").status_code == 401
    assert client.get("/api/admin/status", headers={"Authorization": "Bearer " + "x" * 40}).status_code == 200
    cfg = client.get("/api/admin/config", headers={"Authorization": "Bearer " + "x" * 40}).json()
    assert "api_key_configured" in cfg and "x" * 40 not in str(cfg)


def test_live_empty_state(client):
    j = client.get("/api/live").json()
    assert j["stale"] is True and j["matches"] == []


def test_tournament_endpoints(client):
    assert client.get("/api/tournaments").json()["items"]
    s = client.get("/api/tournaments/example-league/standings").json()
    assert "ACTUAL" in s["label"]
    assert client.get("/api/tournaments/nope/standings").status_code == 404
