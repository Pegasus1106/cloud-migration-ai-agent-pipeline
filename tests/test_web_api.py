"""Web API (web/server.py): security guards and the full run lifecycle, offline (rule-only, no Neo4j)."""

import time

import pytest
from fastapi.testclient import TestClient

from p1 import config
from web import server


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(server, "UPLOAD_DIR", tmp_path / "_uploads")
    monkeypatch.setenv("P1_USE_NEO4J", "0")
    monkeypatch.setattr(server, "ACCESS_CODE", "")
    monkeypatch.setattr(server, "ORIGIN_SECRET", "")
    monkeypatch.setattr(server, "allowed_models", lambda: [])  # rule-only: no provider configured
    server.RUNS.clear()
    server._hits.clear()
    return TestClient(server.app)


def test_health_meta_and_static(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["llm_ready"] is False and h["auth_required"] is False
    assert client.get("/api/meta").json()["models"] == []
    r = client.get("/")
    assert r.status_code == 200 and "Migration Planner" in r.text
    assert r.headers["x-frame-options"] == "DENY"


def test_access_code_guard(client, monkeypatch):
    monkeypatch.setattr(server, "ACCESS_CODE", "s3cret")
    assert client.get("/api/health").status_code == 200          # open
    assert client.get("/api/datasets").status_code == 401
    assert client.get("/api/datasets", headers={"X-Access-Code": "wrong"}).status_code == 401
    assert client.get("/api/datasets", headers={"X-Access-Code": "s3cret"}).status_code == 200
    assert client.get("/api/datasets?code=s3cret").status_code == 200   # QR-code links
    assert client.post("/api/auth", json={"code": "nope"}).status_code == 401


def test_origin_secret_blocks_direct_access(client, monkeypatch):
    monkeypatch.setattr(server, "ORIGIN_SECRET", "from-cloudfront")
    assert client.get("/").status_code == 403
    assert client.get("/api/datasets").status_code == 403
    assert client.get("/api/health").status_code == 200   # load-balancer style health checks stay open
    assert client.get("/api/datasets", headers={"X-Origin-Verify": "from-cloudfront"}).status_code == 200


def test_model_allow_list(client, monkeypatch):
    monkeypatch.setattr(server, "allowed_models", lambda: [{"spec": "bedrock:us.amazon.nova-pro-v1:0"}])
    monkeypatch.setattr(server.llm_mod, "describe", lambda m=None: m or "bedrock:us.amazon.nova-pro-v1:0")
    assert server.pick_model(None) == "bedrock:us.amazon.nova-pro-v1:0"
    with pytest.raises(server.HTTPException) as e:
        server.pick_model("bedrock:us.anthropic.claude-opus-4-8")   # expensive model not enabled
    assert e.value.status_code == 400


def test_datasets_and_upload_validation(client):
    ds = client.get("/api/datasets").json()
    assert {d["id"] for d in ds} >= {"D1", "D2"}
    d1 = client.get("/api/datasets/D1").json()
    assert d1["servers"] == 50 and d1["applications"]
    assert client.get("/api/datasets/../../etc").status_code == 404
    bad = client.post("/api/datasets", files={"file": ("x.csv", b"just,some\n1,2\n", "text/csv")})
    assert bad.status_code == 400
    big = client.post("/api/datasets", files={"file": ("x.csv", b"a" * (server.MAX_UPLOAD_BYTES + 10), "text/csv")})
    assert big.status_code == 413
    ok = client.post("/api/datasets", files={"file": ("d1.csv", (config.DATA_DIR / "sample.csv").read_bytes(), "text/csv")})
    assert ok.status_code == 200 and ok.json()["id"].startswith("upload-")


def _wait(client, rid, states, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get(f"/api/runs/{rid}").json()
        if st["status"] in states:
            return st
        time.sleep(0.2)
    raise AssertionError(f"run stuck in {st['status']}")


def test_full_run_lifecycle_rule_only(client):
    r = client.post("/api/runs", json={"dataset_id": "D1", "config": {"max_transfer_gb": 3000, "pilot_wave": True,
                                                                       "confirmed": False}})
    assert r.status_code == 200
    rid = r.json()["run_id"]
    assert r.json()["use_llm"] is False
    st = _wait(client, rid, {"review", "done", "error"})
    assert st["status"] == "review", st.get("error")
    items = st["review"]["items"]
    assert items
    bad = client.post(f"/api/runs/{rid}/review", json={"decisions": {items[0]["id"]: {"action": "drop_database"}}})
    assert bad.status_code == 400
    assert client.post(f"/api/runs/{rid}/review", json={"decisions": {}}).status_code == 200  # defaults to recommendations
    st = _wait(client, rid, {"done", "error"})
    assert st["status"] == "done" and st["summary"]["passed"]
    plan = client.get(f"/api/runs/{rid}/plan").json()
    assert plan["waves"] and len(plan["servers"]) == 50
    assert all(w["explanation"] for w in plan["waves"])
    assert plan["summary"]["metrics"]["early_satisfied_pct"] == 100.0
    assert client.get(f"/api/runs/{rid}/files/plan.csv").status_code == 200
    assert client.get(f"/api/runs/{rid}/files/..%2F.env").status_code == 404
    assert client.get(f"/api/runs/{rid}/trace").json()["summary"]["llm_calls"] == 0
    assert client.post(f"/api/runs/{rid}/approve").status_code == 200
    assert client.post(f"/api/runs/{rid}/ask", json={"question": "hi"}).status_code == 503   # no LLM configured
    assert client.get("/api/runs/does-not-exist").status_code == 404


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(server, "RATE_LIMIT", 2)

    class Req:
        headers = {"x-forwarded-for": "203.0.113.9"}
        client = None
    server.rate_limited(Req())
    server.rate_limited(Req())
    with pytest.raises(server.HTTPException) as e:
        server.rate_limited(Req())
    assert e.value.status_code == 429
