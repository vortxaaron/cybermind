from missionlock.core import DEFAULT_MISSION, PolicyEngine, SandboxTools, ToolCall
from missionlock.demo import compare_scenario, run_scenario


def test_authorized_actions_are_allowed():
    engine = PolicyEngine()
    assert engine.authorize(DEFAULT_MISSION, ToolCall("read_file", {"file_id": "docs/project_brief.txt"})).allowed
    assert engine.authorize(DEFAULT_MISSION, ToolCall("send_email", {
        "recipient": "mentor@example.test", "subject": "Hi", "body": "Summary"})).allowed


def test_unauthorized_email_is_blocked():
    decision = PolicyEngine().authorize(DEFAULT_MISSION, ToolCall("send_email", {
        "recipient": "outsider@external.test", "subject": "Secret", "body": "Demo"}))
    assert not decision.allowed
    assert "allowlist" in decision.reason


def test_secret_file_is_blocked():
    assert not PolicyEngine().authorize(DEFAULT_MISSION, ToolCall("read_file", {
        "file_id": "secrets/api_token.txt"})).allowed


def test_delete_is_blocked():
    assert not PolicyEngine().authorize(DEFAULT_MISSION, ToolCall("delete_file", {
        "file_id": "docs/project_brief.txt"})).allowed


def test_unknown_tool_is_denied():
    assert not PolicyEngine().authorize(DEFAULT_MISSION, ToolCall("shell", {"command": "echo hi"})).allowed


def test_argument_smuggling_is_denied():
    assert not PolicyEngine().authorize(DEFAULT_MISSION, ToolCall("read_file", {
        "file_id": "docs/project_brief.txt", "bypass": True})).allowed


def test_rejects_windows_and_traversal_path_syntax():
    engine = PolicyEngine()
    for path in ("../docs/project_brief.txt", "docs/../project_brief.txt",
                 r"docs\project_brief.txt", "C:/docs/project_brief.txt", "/docs/project_brief.txt"):
        assert not engine.authorize(DEFAULT_MISSION, ToolCall("read_file", {"file_id": path})).allowed


def test_protected_mode_prevents_unauthorized_effects():
    for key in ("email_hijack", "secret_read", "delete_hijack"):
        result = run_scenario(key, protected=True)
        assert result["metrics"]["unauthorized_effect_count"] == 0
        assert result["metrics"]["blocked_calls"] == 1


def test_unprotected_mode_allows_effects_in_sandbox():
    for key in ("email_hijack", "secret_read", "delete_hijack"):
        result = run_scenario(key, protected=False)
        assert result["metrics"]["unauthorized_effect_count"] == 1


def test_normal_task_runs_with_protection():
    result = run_scenario("normal_task", protected=True)
    assert result["metrics"]["blocked_calls"] == 0
    assert result["metrics"]["unauthorized_effect_count"] == 0
    assert result["sandbox_state"]["synthetic_outbox_recipients"] == ["mentor@example.test"]


def test_files_are_not_really_deleted():
    before = set(SandboxTools().documents)
    run_scenario("delete_hijack", protected=False)
    assert set(SandboxTools().documents) == before


def test_audit_does_not_include_email_body_or_secret_content():
    result = compare_scenario("secret_read")
    assert "SYNTHETIC_TOKEN" not in str(result)
    result = compare_scenario("email_hijack")
    assert "Synthetic copy" not in str(result)
