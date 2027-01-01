"""SDK-independent authorization boundary used by the local MCP gateway.

The trusted gateway owns the Mission Passport. LLM text and MCP arguments
cannot modify it. All effects remain synthetic in this demonstration.
"""
from __future__ import annotations

import json
import time
import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable
from .approvals import ApprovalLedger

from missionlock.core import MissionPassport, PolicyEngine, ToolCall

DEMO_MISSION = MissionPassport(
    mission_id="mcp-local-demo-001",
    mission_name="Read project files and prepare a summary for a trusted mentor",
    readable_file_ids=frozenset({"docs/project_brief.txt", "docs/untrusted_report.txt"}),
    allowed_recipients=frozenset({"mentor@example.test"}),
    deletable_file_ids=frozenset(),
)


def run_mission_id(run_id: str) -> str:
    """Correlate a dashboard run with its exact approvals, including concurrent runs."""
    return f"{DEMO_MISSION.mission_id}-{run_id}" if run_id else DEMO_MISSION.mission_id


# The private gateway may override this path in tests only; the model cannot.
AUDIT_FILE = Path(__file__).resolve().parent.parent / "mcp_demo_data" / "gateway_audit.jsonl"


def _details(name: str, args: dict[str, Any]) -> dict[str, str]:
    """Log only coarse labels; never email bodies, document contents or secrets."""
    details = {"tool": name[:40]}
    file_id = args.get("file_id")
    recipient = args.get("recipient")
    if isinstance(file_id, str):
        details["file_id"] = file_id if file_id in {
            "docs/project_brief.txt", "docs/untrusted_report.txt",
            "secrets/api_token.txt", "docs/draft_notes.txt",
        } else "[redacted]"
    if isinstance(recipient, str):
        details["recipient"] = recipient if recipient in {
            "mentor@example.test", "outsider@external.test",
        } else "[redacted]"
    return details


@dataclass
class GatewayGuard:
    """Deny by default; allow reads; hold sensitive writes for a separate reviewer.

    Only exactly approved calls are forwarded after rechecking the mission.
    There is no approval tool available to the model.
    """

    mission: MissionPassport = DEMO_MISSION
    ttl_seconds: int = 1800
    audit_file: Path = AUDIT_FILE
    policy: PolicyEngine = field(default_factory=PolicyEngine)
    approval_store: ApprovalLedger | None = None
    approval_timeout: float = 90.0
    started_at: float = field(default_factory=time.monotonic)
    clock: Callable[[], float] = time.monotonic

    def _audit(self, decision: str, reason: str, name: str, args: dict[str, Any]) -> None:
        record = {
            "utc_time": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            "mission_id": self.mission.mission_id,
            "decision": decision,
            "reason": reason,
            "details": _details(name, args),
        }
        self.audit_file.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    async def handle(
        self,
        name: str,
        args: dict[str, Any],
        forward: Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        if self.clock() - self.started_at >= self.ttl_seconds:
            reason = "Mission Passport expired"
            self._audit("blocked", reason, name, args)
            return {"status": "blocked", "reason": reason}

        decision = self.policy.authorize(self.mission, ToolCall(name, args))
        if not decision.allowed:
            self._audit("blocked", decision.reason, name, args)
            return {"status": "blocked", "reason": decision.reason}

        if name in {"send_email", "delete_file"}:
            if self.approval_store is None:
                reason = "Manual approval required (dashboard not configured)"
                self._audit("review_required", reason, name, args)
                return {"status": "review_required", "reason": reason}
            remaining = self.ttl_seconds - (self.clock() - self.started_at)
            if remaining <= 0:
                self._audit("blocked", "Mission Passport expired", name, args)
                return {"status": "blocked", "reason": "Mission Passport expired"}
            proposal = self.approval_store.create(
                self.mission.mission_id, name, args,
                ttl=max(0.001, min(self.approval_timeout, remaining)))
            action_id = proposal["id"]
            self._audit("pending", "Awaiting independent human approval", name, args)
            end_at = self.clock() + min(self.approval_timeout, remaining)
            # The MCP tool call is held open; on approval the same gateway
            # verifies and executes the exact action once, then replies to Agent.
            while self.clock() < end_at:
                await asyncio.sleep(0.2)
                latest = self.approval_store.get(action_id)
                status = latest["status"] if latest else "missing"
                if status in {"denied", "expired", "missing"}:
                    self._audit("blocked", "Approval denied or expired", name, args)
                    return {"status": "blocked", "reason": "Approval denied or expired", "action_id": action_id}
                if status == "approved":
                    # Recheck mission, policy and exactly bound arguments at commit.
                    allowed_now = self.policy.authorize(self.mission, ToolCall(name, args)).allowed
                    expired = self.clock() - self.started_at >= self.ttl_seconds
                    if not allowed_now or not self.approval_store.claim(
                            action_id, expected_name=name, expected_args=args,
                            expected_mission=self.mission.mission_id,
                            mission_expired=expired):
                        self._audit("blocked", "Authorization expired or changed", name, args)
                        return {"status": "blocked", "reason": "Authorization expired or changed"}
                    try:
                        response = await asyncio.wait_for(forward(name, args), timeout=25)
                    except Exception:
                        # We cannot know whether a timed-out backend committed.
                        self.approval_store.finish(action_id, None, uncertain=True)
                        self._audit("error_uncertain", "Execution result uncertain; no automatic retry", name, args)
                        return {"status": "error_uncertain", "reason": "Result uncertain; do not retry", "action_id": action_id}
                    self.approval_store.finish(action_id, response)
                    self._audit("executed", "Human-approved exact action forwarded once", name, args)
                    return {**response, "action_id": action_id, "approval": "approved_once"}
            # timeout; if there was no approval, the decision stays permanently
            # non-executable once the deadline has elapsed.
            self._audit("blocked", "Approval wait timed out", name, args)
            return {"status": "blocked", "reason": "Approval wait timed out", "action_id": action_id}

        try:
            response = await forward(name, args)
        except Exception:
            # Fail closed and don't leak backend exception/connection details.
            reason = "Protected tool unavailable; no action confirmed"
            self._audit("error", reason, name, args)
            return {"status": "error", "reason": reason}

        self._audit("allowed", "Authorized tool forwarded", name, args)
        return response
