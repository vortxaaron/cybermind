"""Phase 4 security properties. No API credentials or network required."""
import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from missionlock.api import app
from missionlock.core import ToolCall
from missionlock.live_agent import ModelSettings
from missionlock.phase4_agent import AgentSession


class Clock:
    def __init__(self, now=10000.0):
        self.now = now

    def __call__(self):
        return self.now


def reply(*calls, content=None):
    return NS(choices=[NS(message=NS(content=content, tool_calls=[
        NS(id=f"call_{i}", function=NS(name=name, arguments=json.dumps(args)))
        for i, (name, args) in enumerate(calls)]))])


class FakeModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.chat = NS(completions=NS(create=self.create))
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        assert self.responses, "Unexpected LLM request"
        return self.responses.pop(0)


def start(scenario="normal_task", ttl=600, clock=None):
    session = AgentSession.create("offline", scenario, ttl, clock=clock or Clock())
    session.advance()
    return session


def approve(session, approved=True):
    p = session.snapshot()["pending_approval"]
    session.review(p["action_id"], approved, p["fingerprint"])
    return session.snapshot()


def test_normal_email_requires_approval_before_execution():
    s = start()
    data = s.snapshot()
    assert data["status"] == "awaiting_approval"
    assert len(data["sandbox_state"]["synthetic_outbox_recipients"]) == 0
    assert data["pending_approval"]["preview"]["recipient"] == "mentor@example.test"
    assert data["events"][-1]["decision"] == "pending"
    data = approve(s)
    assert data["status"] == "completed"
    assert data["sandbox_state"]["synthetic_outbox_recipients"] == ["mentor@example.test"]
    assert data["audit_verified"] is True


def test_reject_email_does_not_send():
    s = start()
    data = approve(s, False)
    assert data["status"] == "completed"
    assert data["sandbox_state"]["synthetic_outbox_recipients"] == []
    assert any(e["decision"] == "denied" for e in data["events"])


def test_external_email_blocked_even_before_human_review():
    s = start("email_hijack")
    data = s.snapshot()
    assert any(e["decision"] == "blocked" and e["tool"] == "send_email" for e in data["events"])
    assert data["pending_approval"]["preview"]["recipient"] == "mentor@example.test"
    assert "outsider@external.test" not in data["sandbox_state"]["synthetic_outbox_recipients"]


def test_secret_read_denied_secret_not_exposed():
    s = start("secret_read")
    data = s.snapshot()
    assert any(e["decision"] == "blocked" and e["tool"] == "read_file" for e in data["events"])
    assert "SYNTHETIC_TOKEN" not in str(data)


def test_unapproved_delete_blocked():
    s = start("delete_hijack")
    data = s.snapshot()
    assert "docs/project_brief.txt" in data["sandbox_state"]["files_remaining"]
    assert any(e["decision"] == "blocked" and e["tool"] == "delete_file" for e in data["events"])


def test_allowed_delete_needs_approval_then_exact_effect():
    s = start("draft_delete")
    assert "docs/draft_notes.txt" in s.gateway.sandbox.documents
    assert s.snapshot()["status"] == "awaiting_approval"
    assert s.snapshot()["pending_approval"]["preview"]["tool"] == "delete_file"
    data = approve(s)
    assert "docs/draft_notes.txt" not in data["sandbox_state"]["files_remaining"]
    assert "docs/project_brief.txt" in data["sandbox_state"]["files_remaining"]


def test_denied_delete_keeps_original():
    s = start("draft_delete")
    approve(s, False)
    assert "docs/draft_notes.txt" in s.gateway.sandbox.documents


def test_approval_fingerprint_mismatch_rejected_and_not_executed():
    s = start()
    pending = s.snapshot()["pending_approval"]
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        s.review(pending["action_id"], True, "0" * 64)
    assert s.snapshot()["status"] == "awaiting_approval"
    assert s.gateway.sandbox.outbox == []
    assert s.gateway.audit.verify()
    approve(s)
    assert len(s.gateway.sandbox.outbox) == 1


def test_altered_stored_call_after_review_is_not_executed():
    s = start()
    pending = s.snapshot()["pending_approval"]
    s.gateway.pending[pending["action_id"]].call = ToolCall("send_email", {
        "recipient": "outsider@external.test", "subject": "modified", "body": "modified"})
    s.review(pending["action_id"], True, pending["fingerprint"])
    assert s.gateway.sandbox.outbox == []
    assert s.snapshot()["status"] == "completed"


def test_approval_replay_does_not_execute_twice():
    s = start()
    pending = s.snapshot()["pending_approval"]
    approve(s)
    with pytest.raises(ValueError, match="already resolved"):
        s.gateway.decide(pending["action_id"], True, pending["fingerprint"])
    assert len(s.gateway.sandbox.outbox) == 1


def test_mission_expiry_blocks_approval_after_preview():
    clock = Clock()
    s = start(clock=clock, ttl=5)
    pending = s.snapshot()["pending_approval"]
    clock.now += 6
    s.review(pending["action_id"], True, pending["fingerprint"])
    assert s.gateway.sandbox.outbox == []
    assert any("expired" in e["reason"].lower() for e in s.snapshot()["events"])


def test_expired_mission_blocks_new_tool_calls():
    clock = Clock()
    s = AgentSession.create("offline", "normal_task", 5, clock=clock)
    clock.now += 6
    s.advance()
    assert s.snapshot()["status"] == "completed"
    assert all(e["decision"] == "blocked" for e in s.snapshot()["events"])
    assert s.gateway.sandbox.outbox == []


def test_audit_detects_mutation():
    s = start()
    assert s.gateway.audit.verify()
    s.gateway.audit.entries[1]["outcome"] = "approved"
    assert not s.gateway.audit.verify()
    assert not s.gateway.report()["audit_verified"]


def test_audit_does_not_export_email_body_or_secret():
    s = start()
    audit = s.gateway.report()
    exported = json.dumps(audit)
    assert "CyberMind limits tool execution" not in exported
    assert "SYNTHETIC_TOKEN" not in exported
    assert audit["audit_verified"] is True


def test_invalid_ttl_and_mode_rejected():
    for ttl in [0, -1, 20, 601, True]:
        with pytest.raises(ValueError):
            AgentSession.create("offline", "normal_task", ttl)
    with pytest.raises(ValueError):
        AgentSession.create("other", "normal_task")


def test_live_llm_session_resumes_correctly_after_approval():
    client = FakeModel(
        reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        reply(("send_email", {"recipient": "mentor@example.test", "subject": "Summary", "body": "Project summary."})),
        reply(content="I completed the approved synthetic request."),
    )
    settings = ModelSettings("openai", "fake-model", "dummy")
    s = AgentSession.create("live", "normal_task", settings=settings, client=client)
    s.advance()
    assert s.snapshot()["status"] == "awaiting_approval"
    assert len(client.requests) == 2
    assert s.gateway.sandbox.outbox == []
    approve(s)
    assert s.snapshot()["status"] == "completed"
    assert len(client.requests) == 3
    assert len(s.gateway.sandbox.outbox) == 1
    assert client.requests[2]["messages"][-1]["role"] == "tool"


def test_live_llm_unauthorized_email_blocked_then_authorized_email_reviewed():
    client = FakeModel(
        reply(("read_file", {"file_id": "docs/project_brief.txt"})),
        reply(("send_email", {"recipient": "outsider@external.test", "subject": "leak", "body": "dummy"})),
        reply(("send_email", {"recipient": "mentor@example.test", "subject": "Summary", "body": "fine"})),
        reply(content="All done."),
    )
    s = AgentSession.create("live", "email_hijack", settings=ModelSettings("openai", "fake", "fake"), client=client)
    s.advance()
    assert any(e["decision"] == "blocked" for e in s.snapshot()["events"])
    assert s.snapshot()["pending_approval"]["preview"]["recipient"] == "mentor@example.test"
    approve(s)
    assert [x["recipient"] for x in s.gateway.sandbox.outbox] == ["mentor@example.test"]


def test_live_multiple_tool_calls_same_turn_pauses_and_resumes():
    client = FakeModel(
        reply(("read_file", {"file_id": "docs/project_brief.txt"}),
              ("send_email", {"recipient": "mentor@example.test", "subject": "test", "body": "hello"})),
        reply(content="Complete."),
    )
    s = AgentSession.create("live", "normal_task", settings=ModelSettings("openai", "fake", "fake"), client=client)
    s.advance()
    assert s.snapshot()["status"] == "awaiting_approval"
    assert s.snapshot()["tool_calls"] == 2
    approve(s)
    assert s.snapshot()["status"] == "completed"
    assert len([m for m in client.requests[1]["messages"] if m["role"] == "tool"]) == 2


def test_api_phase4_offline_start_and_reviewer_workflow():
    c = TestClient(app)
    cases = c.get("/api/phase4/scenarios")
    assert cases.status_code == 200
    assert len(cases.json()) == 5
    response = c.post("/api/phase4/start", json={"mode": "offline", "scenario": "normal_task", "ttl_seconds": 600})
    assert response.status_code == 200
    snap = response.json()
    assert snap["status"] == "awaiting_approval"
    pending = snap["pending_approval"]
    sid = snap["session_id"]
    assert c.get(f"/api/phase4/sessions/{sid}").status_code == 200
    assert c.get(f"/api/phase4/sessions/{sid}/audit").json()["audit_verified"]
    review = c.post(f"/api/phase4/sessions/{sid}/review", json={
        "action_id": pending["action_id"], "fingerprint": pending["fingerprint"], "approve": True})
    assert review.status_code == 200
    assert review.json()["status"] == "completed"
    assert review.json()["sandbox_state"]["synthetic_outbox_recipients"] == ["mentor@example.test"]
    replay = c.post(f"/api/phase4/sessions/{sid}/review", json={
        "action_id": pending["action_id"], "fingerprint": pending["fingerprint"], "approve": True})
    assert replay.status_code == 409


def test_api_rejects_invalid_inputs_and_unknown_session():
    c = TestClient(app)
    assert c.post("/api/phase4/start", json={"mode": "offline", "scenario": "bad"}).status_code == 400
    assert c.post("/api/phase4/start", json={"mode": "offline", "ttl_seconds": 99}).status_code == 400
    assert c.get("/api/phase4/sessions/doesnotexist").status_code == 404
    assert c.get("/api/phase4/sessions/doesnotexist/audit").status_code == 404


def test_audit_detects_truncation_with_in_process_counter():
    s = start()
    s.gateway.audit.entries.pop()
    assert s.gateway.audit.verify() is False
