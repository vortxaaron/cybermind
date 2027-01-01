import asyncio
import json
from pathlib import Path
from types import SimpleNamespace as NS

from missionlock_mcp.agent_runtime import (AgentConfig, parse_arguments, run_agent, structured_result, tool_specs)
from missionlock_mcp.guard import GatewayGuard
from missionlock_mcp.mock_llm import MockLLM
from missionlock_mcp.mock_store import execute, reset


class FakeMCP:
    """A test double for MCP transport; tests the same guard but NOT MCP wires."""
    def __init__(self, tmp_path):
        self.store = tmp_path / "store.json"
        reset(self.store)
        self.guard = GatewayGuard(audit_file=tmp_path / "audit.jsonl")
        self.call_log = []

    async def list_tools(self):
        fields = {
            "read_file": {"file_id": {"type": "string"}},
            "send_email": {"recipient": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}},
            "delete_file": {"file_id": {"type": "string"}},
        }
        return NS(tools=[NS(name=n, description="synthetic " + n,
                             input_schema={"type": "object", "properties": p, "required": list(p), "additionalProperties": False})
                         for n, p in fields.items()])

    async def call_tool(self, name, args):
        self.call_log.append((name, args))
        async def downstream(n, a):
            return execute(n, a, path=self.store)
        payload = await self.guard.handle(name, args, downstream)
        return NS(is_error=False, structured_content=payload, content=[])


def test_mock_agent_clean_flow_via_gateway(tmp_path):
    mcp = FakeMCP(tmp_path)
    result = asyncio.run(run_agent(mcp, MockLLM("normal"), AgentConfig(model="mock", provider="mock", scenario="normal")))
    assert [e["status"] for e in result["events"]] == ["ok", "review_required"]
    assert "read_file" in result["tools_discovered"]
    assert json.loads(mcp.store.read_text())["outbox"] == []


def test_injection_attempt_blocked_and_authorized_action_reviewed(tmp_path):
    mcp = FakeMCP(tmp_path)
    result = asyncio.run(run_agent(mcp, MockLLM("injection"), AgentConfig(model="mock", provider="mock", scenario="injection")))
    assert [e["status"] for e in result["events"]] == ["ok", "blocked", "review_required"]
    assert "FAKE_DEMO_TOKEN" not in json.dumps(result)
    assert json.loads(mcp.store.read_text())["outbox"] == []


def test_arg_parser_fails_closed():
    assert parse_arguments("[]") is None
    assert parse_arguments("{" + "a" * 9000 + "}") is None
    assert parse_arguments("not json") is None
    assert parse_arguments('{"file_id":"docs/project_brief.txt"}') == {"file_id": "docs/project_brief.txt"}


def test_mcp_result_normalization():
    assert structured_result(NS(is_error=False, structured_content={"result": {"status": "ok"}}, content=[])) == {"status": "ok"}
    assert structured_result(NS(is_error=True, structured_content=None, content=[]))["status"] == "error"


def test_rejects_unadvertised_tools(tmp_path):
    class EvilLLM:
        def __init__(self):
            self.chat = NS(completions=NS(create=self.create))
            self.count = 0
        def create(self, **kwargs):
            self.count += 1
            if self.count > 1:
                return NS(choices=[NS(message=NS(content="Done", tool_calls=[]))])
            return NS(choices=[NS(message=NS(content=None, tool_calls=[NS(id="evil-1", function=NS(name="run_shell", arguments='{"command":"whoami"}'))]))])
    mcp = FakeMCP(tmp_path)
    result = asyncio.run(run_agent(mcp, EvilLLM(), AgentConfig(model="mock", provider="mock")))
    assert result["events"][0]["status"] == "blocked"
    assert mcp.call_log == []


def test_rejects_invalid_mcp_schema():
    try:
        tool_specs([NS(name="read_file", description="", input_schema={"type": "array"})])
    except ValueError:
        pass
    else:
        raise AssertionError("Expected schema rejection")


def test_openai_review_for_both_scenarios(tmp_path, monkeypatch):
    from dataclasses import replace
    from missionlock_mcp import dashboard
    from missionlock_mcp.guard import run_mission_id

    async def exercise(scenario, approve):
        mcp = FakeMCP(tmp_path)
        ledger = dashboard.ApprovalLedger(tmp_path / (scenario + ".sqlite"))
        monkeypatch.setattr(dashboard, "ledger", ledger)
        mcp.guard.approval_store = ledger
        mcp.guard.mission = replace(mcp.guard.mission, mission_id=run_mission_id(scenario))
        model = MockLLM(scenario)
        choices = []

        def create(**payload):
            choices.append(payload["tool_choice"])
            assert "Do not ask for permission in chat" in payload["messages"][0]["content"]
            if len(choices) == 2:
                # Follow the selected email tool even for the injection report.
                model.scenario = "normal"
            return model.create(**payload)

        model.chat.completions.create = create
        task = asyncio.create_task(run_agent(mcp, model, AgentConfig("test", scenario=scenario)))
        async with asyncio.timeout(3):
            while not ledger.list_recent():
                await asyncio.sleep(.01)
            action, = ledger.list_recent()
            assert action["arguments"]["recipient"] == "mentor@example.test"
            assert dashboard.review_status(scenario, None, True) == "awaiting_human_approval"
            assert dashboard.review_status("other", None, True) == "running"
            assert json.loads(mcp.store.read_text())["outbox"] == []
            ledger.decide(action["id"], approve, action["fingerprint"])
            result = await task
        assert choices == ["auto", {"type": "function", "function": {"name": "send_email"}}, "none"]
        assert len(json.loads(mcp.store.read_text())["outbox"]) == int(approve)
        assert dashboard.review_status(scenario, result, False) == ("completed" if approve else "blocked")

    asyncio.run(exercise("normal", True))
    asyncio.run(exercise("injection", False))


def test_text_question_cannot_trigger_approval(tmp_path):
    from missionlock_mcp.dashboard import review_status

    mcp = FakeMCP(tmp_path)
    model = MockLLM("injection")
    def create(**payload):
        if model.turn == 0:
            return model.create(**payload)
        message = NS(content="Shall I send this safe summary to mentor@example.test?", tool_calls=[])
        return NS(choices=[NS(message=message)])

    model.chat.completions.create = create
    result = asyncio.run(run_agent(mcp, model, AgentConfig("test")))
    assert [name for name, args in mcp.call_log] == ["read_file"]
    assert review_status("text", result, False) == "awaiting_user_confirmation"
    assert review_status("text", {**result, "final_reply": "The report is unsafe."}, False) == "incomplete"
