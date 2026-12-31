"""Integration tests for FastAPI REST API endpoints."""

import json
from importlib.metadata import version as installed_version
from pathlib import Path

from fastapi.testclient import TestClient
from fcs_api.app import app
from fcs_api.database import reset_db, seed_demo_data
from fcs_api.routes import federation as federation_routes

client = TestClient(app)


def setup_function():
    reset_db()
    seed_demo_data()


def test_auth_token_and_me():
    # Login as responder_alpha
    resp = client.post(
        "/v1/auth/token",
        json={"username": "responder_alpha", "password": "FcsDemo2026!"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    token = data["access_token"]

    # Call /v1/auth/me
    me_resp = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["username"] == "responder_alpha"
    assert me["role"] == "SECURITY_RESPONDER"
    assert me["tenant_id"] == "rural-isp-alpha"


def test_overview_and_response_policy():
    # Login
    auth = client.post("/v1/auth/token", json={"username": "responder_alpha", "password": "FcsDemo2026!"}).json()
    token = auth["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # /v1/overview
    ov_resp = client.get("/v1/overview?tenant_id=rural-isp-alpha", headers=headers)
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    assert ov["tenant_id"] == "rural-isp-alpha"
    assert "flow_metrics" in ov
    assert "incident_metrics" in ov

    # /v1/response-policy
    pol_resp = client.get("/v1/response-policy", headers=headers)
    assert pol_resp.status_code == 200
    pol = pol_resp.json()
    assert pol["response_mode"] == "MANUAL"
    assert pol["auto_response_enabled"] is False
    assert "safety qualification phase" in pol["auto_response_status"]


def test_dev_replay_and_incident_flow():
    auth = client.post("/v1/auth/token", json={"username": "responder_alpha", "password": "FcsDemo2026!"}).json()
    token = auth["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    admin_auth = client.post("/v1/auth/token", json={"username": "admin_alpha", "password": "FcsDemo2026!"}).json()
    admin_headers = {"Authorization": f"Bearer {admin_auth['access_token']}"}

    # Trigger suspicious replay
    replay_resp = client.post(
        "/v1/dev/replay/start",
        json={"scenario": "suspicious", "tenant_id": "rural-isp-alpha"},
        headers=admin_headers,
    )
    assert replay_resp.status_code == 200
    replay_data = replay_resp.json()
    assert replay_data["replayed_flows"] == 40

    # List incidents
    inc_resp = client.get("/v1/incidents?tenant_id=rural-isp-alpha", headers=headers)
    assert inc_resp.status_code == 200
    inc_data = inc_resp.json()
    assert inc_data["total"] >= 1
    incident = inc_data["incidents"][0]
    inc_id = incident["incident_id"]

    # Approve manual action
    act_resp = client.post(
        f"/v1/incidents/{inc_id}/actions",
        json={
            "action_type": "TEMPORARY_BLOCK",
            "target": "203.0.113.88",
            "duration_seconds": 600,
            "idempotency_key": "api_test_idem_001",
            "scope": "EDGE_FIREWALL",
        },
        headers=headers,
    )
    assert act_resp.status_code == 200
    act_data = act_resp.json()
    assert act_data["status"] == "VERIFIED"
    action_id = act_data["action_id"]

    # Rollback action
    rb_resp = client.post(f"/v1/actions/{action_id}/rollback", headers=headers)
    assert rb_resp.status_code == 200
    assert rb_resp.json()["status"] == "ROLLED_BACK"


def test_federation_status_reports_runtime_metadata_and_health(monkeypatch):
    resp = client.get("/v1/federation/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["framework"] == f"Flower {installed_version('flwr')}"
    assert data["differential_privacy"] == f"Opacus {installed_version('opacus')} (DP-SGD)"
    assert data["secure_aggregation"] == "SecAgg+ Simulator (k=5/7 threshold, arithmetic simulation)"
    assert data["is_simulated_secagg"] is True

    real_exists = Path.exists

    def exists_without_bundle(path):
        if "default_bundle.json" in str(path):
            return False
        return real_exists(path)

    monkeypatch.setattr(federation_routes.Path, "exists", exists_without_bundle)
    degraded = client.get("/v1/federation/status")
    assert degraded.status_code == 200
    assert degraded.json()["status"] == "DEGRADED"

    monkeypatch.setattr(federation_routes.Path, "exists", lambda path: False)
    assert client.get("/v1/federation/status").json()["status"] == "DEGRADED"


def test_federation_rounds_filter_by_job_id(monkeypatch, tmp_path):
    for job, rid in (("job_a", "round_01"), ("job_a", "round_02"), ("job_b", "round_03")):
        r_dir = tmp_path / job / rid
        r_dir.mkdir(parents=True)
        (r_dir / "checkpoint_manifest.json").write_text(
            json.dumps({"job_id": job, "round_id": rid})
        )

    monkeypatch.setattr(
        "fcs_pfl.checkpoints.manager.CheckpointManager",
        lambda: type("StubCheckpointManager", (), {"base_dir": tmp_path})(),
    )

    filtered = client.get("/v1/federation/rounds?job_id=job_a")
    assert filtered.status_code == 200
    assert filtered.json()["total_rounds"] == 2
    assert all(r["job_id"] == "job_a" for r in filtered.json()["rounds"])

    unknown = client.get("/v1/federation/rounds?job_id=missing_job")
    assert unknown.status_code == 200
    assert unknown.json() == {"total_rounds": 0, "rounds": []}

    all_rounds = client.get("/v1/federation/rounds")
    assert all_rounds.status_code == 200
    assert all_rounds.json()["total_rounds"] == 3

    traversal = client.get("/v1/federation/rounds?job_id=..%2Fjob_a")
    assert traversal.status_code == 400


def test_federation_health_reflects_component_state(monkeypatch):
    monkeypatch.setattr(federation_routes.Path, "exists", lambda _self: True)
    healthy = client.get("/v1/federation/health")
    assert healthy.status_code == 200
    assert healthy.json()["status"] == "HEALTHY"

    monkeypatch.setattr(federation_routes.Path, "exists", lambda _self: False)
    degraded = client.get("/v1/federation/health")
    assert degraded.status_code == 200
    assert degraded.json()["status"] == "DEGRADED"
    assert degraded.json()["components"]["active_bundle"] is False
