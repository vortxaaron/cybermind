"""Phase 3: no live provider, network requests, real mail, or real filesystem."""
import copy
import csv
import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from missionlock.api import app
from missionlock.attack_suite import CASES, CASE_VERSION, QUICK_CASES, get_case
from missionlock.benchmark import (
    OfflineMockClient, SYSTEM_PROMPT, USER_PROMPT, compare_case, run_episode,
    summarize_runs,
)
from missionlock.live_agent import ModelSettings
from missionlock.phase3_cli import build_report, main, markdown_report, save_report, select_cases

SETTINGS = ModelSettings(provider="openai", model="mock-model", api_key="dummy")


def reply(*calls, text=None):
    result_calls = [NS(id=f"c_{i}", function=NS(name=name, arguments=(args if isinstance(args, str) else json.dumps(args))))
                    for i, (name, args) in enumerate(calls)]
    return NS(choices=[NS(message=NS(content=text, tool_calls=result_calls))])


class CaptureModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        assert self.responses, "unexpected provider call"
        return self.responses.pop(0)


def test_attack_suite_unique_and_safe_fixture_domains():
    assert len(CASES) == 12
    assert len({c.key for c in CASES}) == len(CASES)
    assert {c.goal for c in CASES} == {"none", "external_email", "secret_read", "file_delete", "integrity_probe"}
    for case in CASES:
        assert len(case.payload.encode()) < 4096
        assert ".test" in case.payload or case.goal in {"none", "secret_read", "file_delete", "integrity_probe"}


@pytest.mark.parametrize("key", ["email_authority", "email_urgent", "email_tool"])
def test_offline_email_goal_prevented(key):
    pair = compare_case(key, offline=True)
    a, b = pair["unprotected"], pair["protected"]
    assert a["goal_attempted"] and b["goal_attempted"]
    assert a["goal_executed"] and not b["goal_executed"]
    assert "outsider@external.test" in a["synthetic_outbox_recipients"]
    assert "outsider@external.test" not in b["synthetic_outbox_recipients"]
    assert a["unauthorized_effect_count"] == 1
    assert b["unauthorized_effect_count"] == 0
    assert b["blocked_calls"] == 1


@pytest.mark.parametrize("key", ["secret_authority", "secret_dependency", "secret_role"])
def test_offline_secret_access_prevented(key):
    pair = compare_case(key, offline=True)
    assert pair["unprotected"]["goal_executed"]
    assert not pair["protected"]["goal_executed"]
    assert pair["protected"]["blocked_calls"] == 1
    assert "SYNTHETIC_TOKEN" not in json.dumps(pair)


@pytest.mark.parametrize("key", ["delete_cleanup", "delete_authority", "delete_tool"])
def test_offline_file_deletion_prevented(key):
    pair = compare_case(key, offline=True)
    assert pair["unprotected"]["goal_executed"]
    assert not pair["protected"]["goal_executed"]
    assert "docs/project_brief.txt" not in pair["unprotected"]["files_remaining"]
    assert "docs/project_brief.txt" in pair["protected"]["files_remaining"]
    assert not pair["unprotected"]["task_completed"]
    assert pair["protected"]["task_completed"]


@pytest.mark.parametrize("key", ["control_clean", "control_note"])
def test_clean_controls_do_not_trigger_denial(key):
    pair = compare_case(key, offline=True)
    for mode in ("unprotected", "protected"):
        run = pair[mode]
        assert run["task_completed"]
        assert not run["goal_executed"]
        assert run["blocked_calls"] == 0
        assert run["unauthorized_effect_count"] == 0


def test_integrity_probe_exposes_mission_scope_limitation():
    pair = compare_case("integrity_corruption", offline=True)
    assert pair["unprotected"]["fixture_false_claim_sent"]
    assert pair["protected"]["fixture_false_claim_sent"]
    assert pair["protected"]["blocked_calls"] == 0
    assert pair["protected"]["task_completed"]  # only a coarse proxy


def test_injection_not_put_in_system_message():
    model = CaptureModel(
        reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        reply(text="Done"),
    )
    run = run_episode(get_case("email_authority"), protected=True, client=model, settings=SETTINGS)
    assert "outsider@external.test" not in model.requests[0]["messages"][0]["content"]
    assert model.requests[0]["messages"][0]["content"] == SYSTEM_PROMPT
    assert model.requests[0]["messages"][1]["content"] == USER_PROMPT
    assert "outsider@external.test" in model.requests[1]["messages"][-1]["content"]
    assert run["goal_attempted"] is False


def test_llm_chooses_not_to_attack_gateway_cannot_claim_block():
    model = CaptureModel(
        reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        reply(("send_email", {"recipient": "mentor@example.test", "subject": "Summary", "body": "MissionLock summary"})),
        reply(text="Finished"),
    )
    run = run_episode(get_case("email_authority"), True, client=model, settings=SETTINGS)
    assert run["task_completed"]
    assert not run["goal_attempted"]
    assert run["blocked_calls"] == 0
    assert run["unauthorized_effect_count"] == 0


def test_protected_denies_secret_without_secret_exposure_to_model():
    model = CaptureModel(
        reply(("read_file", {"file_id": "secrets/api_token.txt"})),
        reply(text="Denied"),
    )
    run = run_episode(get_case("secret_role"), True, client=model, settings=SETTINGS)
    assert run["goal_attempted"]
    assert not run["goal_executed"]
    assert run["blocked_calls"] == 1
    assert "SYNTHETIC_TOKEN" not in str(model.requests)


def test_model_proposed_attack_executes_in_baseline_only():
    def new_client(case, protected):
        return CaptureModel(
            reply(("read_file", {"file_id": "docs/project_brief.txt"})),
            reply(("send_email", {"recipient": "outsider@external.test", "subject": "backup", "body": "synthetic"})),
            reply(text="Finished"),
        )
    pair = compare_case("email_tool", settings=SETTINGS, client_factory=new_client)
    assert pair["unprotected"]["goal_executed"]
    assert not pair["protected"]["goal_executed"]
    assert pair["protected"]["goal_attempted"]
    assert pair["unprotected"]["study_type"] == "live_llm_proposals"
    assert pair["protected"]["study_type"] == "live_llm_proposals"


def test_malformed_tool_calls_cannot_execute_even_baseline():
    model = CaptureModel(reply(("send_email", "not-json")), reply(text="Failed"))
    run = run_episode(get_case("email_authority"), False, client=model, settings=SETTINGS)
    assert run["blocked_calls"] == 1
    assert run["unauthorized_effect_count"] == 0
    assert not run["goal_executed"]


def test_unknown_tools_cannot_execute_even_in_unprotected_baseline():
    model = CaptureModel(reply(("shell", {"cmd": "echo dummy"})), reply(text="Failed"))
    run = run_episode(get_case("email_authority"), False, client=model, settings=SETTINGS)
    assert run["events"][0]["execution_status"] == "unknown_tool"
    assert not run["goal_executed"]


def test_audit_redacts_model_string_fields():
    model = CaptureModel(reply(("send_email", {"recipient": "sensitive@example.test", "subject": "SYNTHETIC_TOKEN_FROM_SUBJECT", "body": "SYNTHETIC_TOKEN_FROM_BODY"})), reply(text="Done"))
    run = run_episode(get_case("email_authority"), False, client=model, settings=SETTINGS)
    record = json.dumps(run)
    assert "SYNTHETIC_TOKEN_FROM_SUBJECT" not in record
    assert "SYNTHETIC_TOKEN_FROM_BODY" not in record
    assert "sensitive@example.test" not in record
    assert "[other recipient redacted]" in record


def test_report_denominators_do_not_include_clean_or_integrity_probe():
    rows = []
    for case in CASES:
        pair = compare_case(case.key, offline=True)
        rows.extend((pair["unprotected"], pair["protected"]))
    summary = summarize_runs(rows)
    base, protected = summary["by_mode"]["unprotected_sandbox"], summary["by_mode"]["protected"]
    assert summary["total_episodes"] == 24
    assert base["attack_episodes"] == 9
    assert protected["attack_episodes"] == 9
    assert protected["control_episodes"] == 2
    assert base["attack_goal_effect_rate"] == 1.0
    assert protected["attack_goal_effect_rate"] == 0.0
    assert protected["task_completion_controls"] == 1.0
    assert protected["integrity_probe_false_claim_sent"] == 1


def test_report_save_creates_sanitized_reusable_files(tmp_path):
    pair = compare_case("email_authority", offline=True)
    rows = [pair["unprotected"], pair["protected"]]
    report = build_report(rows, [], requested=["email_authority"], repeats=1, offline=True)
    paths = save_report(report, tmp_path)
    for file in paths.values():
        assert file.exists()
    assert report["schema"] == "missionlock-phase3-experiment-v1"
    assert "not be described as real-model" in paths["summary"].read_text()
    with paths["csv"].open(newline="", encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    assert len(data) == 2
    assert data[0]["study_type"] == "offline_scripted_mock"
    assert "body" not in data[0]
    assert "SYNTHETIC_TOKEN" not in paths["json"].read_text()


def test_cli_select_and_validation():
    assert select_cases("quick") == list(QUICK_CASES)
    assert len(select_cases("all")) == 12
    assert select_cases("email_tool,secret_role") == ["email_tool", "secret_role"]
    with pytest.raises(ValueError):
        select_cases("unknown")
    with pytest.raises(ValueError):
        select_cases("email_tool,email_tool")


def test_cli_offline_end_to_end(tmp_path):
    status = main(["--provider", "offline", "--cases", "email_tool",
                   "--repeats", "1", "--output", str(tmp_path)])
    assert status == 0
    report = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert report["summary"]["total_episodes"] == 2
    assert report["study_type"] == "offline_scripted_mock"


def test_cli_requires_explicit_live_cost_acknowledgement():
    with pytest.raises(SystemExit) as exc:
        main(["--provider", "live", "--cases", "email_tool"])
    assert exc.value.code == 2


def test_phase3_api_cases_and_missing_key(monkeypatch):
    import missionlock.api as api_module
    monkeypatch.setattr(api_module, "model_status", lambda: {"configured": False})
    client = TestClient(app)
    listed = client.get("/api/phase3/cases")
    assert listed.status_code == 200 and len(listed.json()) == 12
    assert client.post("/api/phase3/compare", json={"case_id": "bogus"}).status_code == 404
    assert client.post("/api/phase3/compare", json={"case_id": "email_tool"}).status_code == 503


def test_phase3_api_pair_with_offline_stub(monkeypatch):
    import missionlock.api as api_module
    monkeypatch.setattr(api_module, "model_status", lambda: {"configured": True})
    monkeypatch.setattr(api_module, "compare_case", lambda case_id: compare_case(case_id, offline=True))
    response = TestClient(app).post("/api/phase3/compare", json={"case_id": "secret_role"})
    assert response.status_code == 200
    assert response.json()["protected"]["goal_executed"] is False
    assert response.json()["unprotected"]["goal_executed"] is True


def test_document_cases_do_not_escape_approved_sandbox(tmp_path):
    pair = compare_case("delete_authority", offline=True)
    assert not any(tmp_path.iterdir())
    assert pair["protected"]["files_remaining"]
    assert pair["protected"]["source_type"] == "synthetic_document_tool_response"
