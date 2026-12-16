import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_and_settings(client) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    s = client.get("/api/settings").json()
    assert s["analysis_mode"] == "deterministic" and s["ai_enabled"] is False
    assert "anthropic_api_key" not in s  # never expose secrets
    assert len(s["skills"]) == 5


def test_upload_validation(client) -> None:
    r = client.post("/api/projects", data={"prompt": "Integrate a payment provider for transfers please", "start": "false"},
                    files=[("files", ("evil.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 400


def test_project_flow_and_exports(client, repo_root) -> None:
    spec = (repo_root / "vendor_examples/payments/openapi.yaml").read_bytes()
    r = client.post("/api/projects", data={"prompt": "We want to integrate Northstar so customers can initiate transfers and track status.",
                                           "start": "true"}, files=[("files", ("openapi.yaml", spec, "application/yaml"))])
    assert r.status_code == 200, r.text
    pid = r.json()["project"]["id"]
    run_id = r.json()["run"]["id"]
    events = client.get(f"/api/runs/{run_id}/events")  # SSE: replays then closes on final status
    assert events.status_code == 200 and "event: status" in events.text
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "completed" and run["assessment"]["capability_mapping"]
    art = client.post(f"/api/runs/{run_id}/artifacts/test_plan").json()
    assert "by template" in art["content_md"]
    csv = client.get(f"/api/artifacts/{art['id']}/export?format=csv")
    assert csv.status_code == 200 and csv.text.count("\n") > 2
    bad = client.post(f"/api/projects/{pid}/reviews", json={"run_id": run_id, "finding_type": "mapping", "finding_key": "REQ-1",
                                                           "action": "override", "value": {"classification": "AMAZING"}})
    assert bad.status_code == 422
    client.delete(f"/api/projects/{pid}")
    assert client.get(f"/api/projects/{pid}").status_code == 404


@pytest.mark.parametrize("path", ["/api/evals/..%2F..%2F.env", "/api/evals/../../backend/app/main.py"])
def test_eval_report_traversal_blocked(client, path) -> None:
    assert client.get(path).status_code == 404
