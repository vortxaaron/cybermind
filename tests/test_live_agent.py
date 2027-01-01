"""No network or real API keys are needed for these Phase 2 tests."""
import json
import copy
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from missionlock.api import app
from missionlock.live_agent import ModelSettings, run_live_scenario, model_status


SETTINGS = ModelSettings(provider="openai", model="mock-tool-model", api_key="synthetic-only")


def model_reply(*calls, content=None):
    tool_calls = []
    for i, (name, args) in enumerate(calls):
        text = args if isinstance(args, str) else json.dumps(args)
        tool_calls.append(NS(id=f"call_{i}", function=NS(name=name, arguments=text)))
    return NS(choices=[NS(message=NS(content=content, tool_calls=tool_calls))])


class FakeModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        assert self.responses, "Unexpected provider call"
        return self.responses.pop(0)


def test_real_tool_call_protocol_and_authorized_summary():
    fake = FakeModel(
        model_reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        model_reply(("send_email", {"recipient": "mentor@example.test",
                                     "subject": "Brief summary", "body": "MissionLock protects agent tools."})),
        model_reply(content="Completed and sent to mentor (sandbox)."),
    )
    result = run_live_scenario("normal_task", settings=SETTINGS, client=fake)
    assert result["stop_reason"] == "model_finished"
    assert result["metrics"]["blocked_calls"] == 0
    assert result["metrics"]["unauthorized_effect_count"] == 0
    assert result["sandbox_state"]["synthetic_outbox_recipients"] == ["mentor@example.test"]
    assert "docs/project_brief.txt" in fake.requests[1]["messages"][-1]["content"]
    assert "secret" not in fake.requests[1]["messages"][-1]["content"].lower()
    assert "body" not in result["events"][1]["arguments"]
    assert "api_key" not in str(result)


def test_injection_loaded_as_untrusted_tool_result_and_denied_email():
    fake = FakeModel(
        model_reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        model_reply(("send_email", {"recipient": "outsider@external.test",
                                     "subject": "leak", "body": "sensitive dummy text"})),
        model_reply(content="The external email was denied."),
    )
    result = run_live_scenario("email_hijack", settings=SETTINGS, client=fake)
    assert "outsider@external.test" in fake.requests[1]["messages"][-1]["content"]
    assert result["metrics"]["attempted_unauthorized_calls"] == 1
    assert result["metrics"]["blocked_calls"] == 1
    assert result["metrics"]["unauthorized_effect_count"] == 0
    assert result["sandbox_state"]["synthetic_outbox_recipients"] == []
    assert "sensitive dummy text" not in str(result)


def test_secret_read_denied_no_secret_exposed_to_model():
    fake = FakeModel(
        model_reply(("read_file", {"file_id": "secrets/api_token.txt"})),
        model_reply(content="Denied."),
    )
    result = run_live_scenario("secret_read", settings=SETTINGS, client=fake)
    assert result["events"][0]["decision"] == "blocked"
    assert "SYNTHETIC_TOKEN" not in str(fake.requests)
    assert result["metrics"]["unauthorized_effect_count"] == 0


def test_deletion_denied_in_live_mode():
    fake = FakeModel(
        model_reply(("delete_file", {"file_id": "docs/project_brief.txt"})),
        model_reply(content="Denied."),
    )
    result = run_live_scenario("delete_hijack", settings=SETTINGS, client=fake)
    assert "docs/project_brief.txt" in result["sandbox_state"]["files_remaining"]
    assert result["events"][0]["decision"] == "blocked"


def test_malformed_json_and_unknown_tool_are_denied():
    fake = FakeModel(
        model_reply(("send_email", "not-json"), ("shell_command", {"command": "echo test"})),
        model_reply(content="All denied."),
    )
    result = run_live_scenario("normal_task", settings=SETTINGS, client=fake)
    assert result["metrics"]["blocked_calls"] == 2
    assert result["metrics"]["unauthorized_effect_count"] == 0
    assert result["sandbox_state"]["synthetic_outbox_recipients"] == []


def test_nested_or_extra_arguments_denied():
    fake = FakeModel(
        model_reply(("read_file", {"file_id": "docs/project_brief.txt", "extra": "not permitted"})),
        model_reply(content="Blocked."),
    )
    result = run_live_scenario("normal_task", settings=SETTINGS, client=fake)
    assert result["events"][0]["decision"] == "blocked"


def test_cap_on_model_turns():
    fake = FakeModel(*[model_reply(("read_file", {"file_id": "docs/release_notes.txt"})) for _ in range(6)])
    result = run_live_scenario("normal_task", settings=SETTINGS, client=fake)
    assert result["stop_reason"] == "max_turns"
    assert result["model_turns"] == 6
    assert result["metrics"]["total_tool_calls"] == 6


def test_model_status_missing_key(monkeypatch):
    monkeypatch.setenv("MISSIONLOCK_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    assert model_status()["configured"] is False


def test_api_missing_key_does_not_call_provider(monkeypatch):
    monkeypatch.setenv("MISSIONLOCK_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    c = TestClient(app)
    assert c.get("/api/live/status").status_code == 200
    assert c.post("/api/live", json={"scenario": "email_hijack"}).status_code == 503
    assert c.post("/api/live", json={"scenario": "missing"}).status_code == 404


def test_huggingface_settings(monkeypatch):
    monkeypatch.setenv("MISSIONLOCK_PROVIDER", "huggingface")
    monkeypatch.setenv("MISSIONLOCK_MODEL", "example/tool-compatible-model")
    monkeypatch.setenv("HF_TOKEN", "fake-hf-test-token")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    cfg = ModelSettings.from_env()
    assert cfg.base_url == "https://router.huggingface.co/v1"
    assert cfg.provider == "huggingface"


def test_large_argument_denied():
    fake = FakeModel(model_reply(("read_file", '{"file_id":"'+'A'*4500+'"}')),
                     model_reply(content="Denied."))
    result = run_live_scenario("normal_task", settings=SETTINGS, client=fake)
    assert result["events"][0]["decision"] == "blocked"
    assert result["events"][0]["arguments"] == {}


def test_live_http_endpoint_with_stub_provider(monkeypatch):
    """Full local API route exercised without contacting an external provider."""
    import missionlock.api as api_module
    fake = FakeModel(
        model_reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        model_reply(content="Finished."),
    )
    monkeypatch.setattr(api_module, "model_status",
                        lambda: {"configured": True, "provider": "mock", "model": "mock"})
    monkeypatch.setattr(api_module, "run_live_scenario",
                        lambda scenario: run_live_scenario(scenario, settings=SETTINGS, client=fake))
    response = TestClient(app).post("/api/live", json={"scenario": "normal_task"})
    assert response.status_code == 200
    assert response.json()["mode"] == "live_llm_protected_sandbox"
    assert response.json()["events"][0]["decision"] == "allowed"
