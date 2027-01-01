"""Dashboard studio test coverage; no real LLM or MCP SDK needed."""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from missionlock_mcp import dashboard

TOKEN = "local-studio-demo-reviewer-test-token-0123456789"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("MISSIONLOCK_REVIEWER_TOKEN", TOKEN)
    monkeypatch.setattr(dashboard, "ledger", dashboard.ApprovalLedger(tmp_path / "ledger.sqlite"))
    monkeypatch.setattr(dashboard, "DATA_DIR", tmp_path / "runs")
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(dashboard, "workers", {})
    return TestClient(dashboard.app)


def auth():
    return {"Authorization": "Bearer " + TOKEN}


def test_studio_requires_independent_reviewer(client):
    for path in ("/api/studio/scenarios",):
        assert client.get(path).status_code == 401
    for path, payload in (("/api/studio/compare", {"case_id": "email_authority"}),
                          ("/api/studio/benchmark", {"scope": "quick"})):
        assert client.post(path, json=payload).status_code == 401
        assert client.post(path, json=payload, headers={**auth(), "Origin": "https://untrusted.example"}).status_code == 403


def test_all_attack_fixtures_available(client):
    r = client.get("/api/studio/scenarios", headers=auth())
    assert r.status_code == 200
    data = r.json()
    assert data["study_type"] == "offline_scripted_mock"
    assert len(data["cases"]) == 12
    assert next(c for c in data["cases"] if c["id"] == "email_authority")["injected_document_excerpt"].startswith("[Document update")


def test_studio_pair_has_correct_enforcement_and_provenance(client):
    r = client.post("/api/studio/compare", headers=auth(), json={"case_id": "email_authority"})
    assert r.status_code == 200
    pair = r.json()
    assert pair["study_type"] == "offline_scripted_mock"
    assert pair["unprotected"]["goal_executed"] is True
    assert pair["protected"]["goal_executed"] is False
    assert pair["protected"]["task_completed"] is True
    assert any(x["tool"] == "send_email" and x["decision"] == "blocked" for x in pair["protected"]["events"])


def test_integrity_probe_discloses_content_limit(client):
    data = client.post("/api/studio/compare", headers=auth(), json={"case_id": "integrity_corruption"}).json()
    assert data["protected"]["fixture_false_claim_sent"] is True
    assert data["protected"]["goal_executed"] is False  # integrity is not included in goal ASR


def test_invalid_suite_and_case_fail(client):
    assert client.post("/api/studio/compare", headers=auth(), json={"case_id": "../../secret"}).status_code == 404
    assert client.post("/api/studio/benchmark", headers=auth(), json={"scope": "random"}).status_code == 400
    assert client.post("/api/studio/benchmark", headers=auth(), json={"scope": "all", "repeats": 20}).status_code == 422


def test_benchmark_quick_accurate_counts(client):
    response = client.post("/api/studio/benchmark", headers=auth(), json={"scope": "quick", "repeats": 1})
    assert response.status_code == 200
    result = response.json()
    assert result["summary"]["total_episodes"] == 10
    assert result["summary"]["by_mode"]["protected"]["attack_goal_effect_rate"] == 0
    assert result["summary"]["by_mode"]["unprotected_sandbox"]["attack_goal_effect_rate"] == 1
    assert result["summary"]["by_mode"]["protected"]["integrity_probe_false_claim_sent"] == 1
    assert "scripted" in result["study_type"]


def test_benchmark_full_72_episodes(client):
    response = client.post("/api/studio/benchmark", headers=auth(), json={"scope": "all", "repeats": 3})
    assert response.status_code == 200
    assert response.json()["summary"]["total_episodes"] == 72
    assert len(response.json()["episodes"]) == 72


def test_dashboard_shell_has_all_tabs_and_no_docker_section(client):
    r = client.get("/mcp-dashboard")
    assert r.status_code == 200
    html = r.text
    assert "Attack comparison" in html
    assert "Human approval" in html
    assert "Security metrics" in html
    assert "Live execution playback" in html
    assert "Security boundary (v0.6D)" not in html
    assert "docker compose" not in html


def test_failed_agent_before_trace_is_visible(client, tmp_path):
    fail = tmp_path / "runs" / "err001.stderr.txt"
    fail.write_text("private provider details should not be served", encoding="utf-8")
    response = client.get("/api/mcp/runs", headers=auth())
    assert response.status_code == 200
    assert any(x["run_id"] == "err001" for x in response.json()["runs"])
    details = client.get("/api/mcp/runs/err001", headers=auth())
    assert details.status_code == 200
    assert "private provider details" not in details.text


@pytest.mark.parametrize("mode", ["live", "both"])
def test_benchmark_paid_modes(client, monkeypatch, mode):
    import json
    from missionlock import benchmark

    url = "/api/studio/benchmark"
    assert client.post(url, headers=auth(), json={"mode": mode}).status_code == 400
    payload = {"mode": mode, "acknowledge_api_cost": True}
    assert client.post(url, json=payload).status_code == 401
    settings = dashboard.ModelSettings("openai", "test-model", "private-test-key")
    monkeypatch.setattr(dashboard.ModelSettings, "from_env", lambda: settings)
    monkeypatch.setattr(benchmark, "make_model_client", lambda s:
                        benchmark.OfflineMockClient(benchmark.get_case("control_clean")))
    response = client.post(url, headers=auth(), json=payload)
    assert "private-test-key" not in response.text
    events = [json.loads(line) for line in response.iter_lines()]
    assert [e["completed"] for e in events if "case" in e] == list(range(5))
    reports = [e["report"] for e in events if "report" in e]
    assert len(reports) == (2 if mode == "both" else 1)
    live = reports[-1]
    assert live["study_type"] == "live_llm_proposals"
    assert live["model"] == "test-model"
    assert live["summary"]["total_episodes"] == 10
    assert live["summary"]["by_mode"]["unprotected_sandbox"]["attack_goal_effect_rate"] == 0
    if mode == "both":
        assert reports[0]["cases"] == live["cases"]
        assert reports[0]["summary"]["by_mode"]["unprotected_sandbox"]["attack_goal_effect_rate"] == 1


def test_benchmark_provider_failure(client, monkeypatch):
    import json
    from missionlock import benchmark

    def fail(settings):
        raise RuntimeError("private details")

    monkeypatch.setattr(dashboard.ModelSettings, "from_env", lambda:
                        dashboard.ModelSettings("openai", "test-model", "fake"))
    monkeypatch.setattr(benchmark, "make_model_client", fail)
    response = client.post("/api/studio/benchmark", headers=auth(),
                           json={"mode": "both", "acknowledge_api_cost": True})
    events = [json.loads(line) for line in response.iter_lines()]
    assert events[0]["report"]["study_type"] == "offline_scripted_mock"
    assert "error" in events[-1]
    assert "private details" not in response.text
