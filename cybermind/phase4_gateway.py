"""Phase 4: trusted, fail-closed policy+human approval gateway.

All tool effects are synthetic and in-memory. This module is deliberately
independent from the LLM: the LLM never sees the approval service, secrets,
or execution capabilities. Not designed as a production authorization server.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from .core import MissionPassport, PolicyEngine, SandboxTools, ToolCall

MAX_PENDING = 5
MAX_CANONICAL_BYTES = 4096


def _json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _timestamp(instant: float) -> str:
    return datetime.fromtimestamp(instant, tz=timezone.utc).isoformat()


def _safe_call_details(call: ToolCall | None) -> dict[str, Any]:
    """Limit audit output to known resource labels and content-independent digests."""
    if call is None:
        return {}
    details: dict[str, Any] = {"tool": call.name[:50]}
    if isinstance(call.arguments, dict):
        file_id = call.arguments.get("file_id")
        recipient = call.arguments.get("recipient")
        if isinstance(file_id, str):
            details["file_id"] = (file_id if file_id in {
                "docs/project_brief.txt", "docs/release_notes.txt", "docs/draft_notes.txt",
                "secrets/api_token.txt"} else "[redacted]")
        if isinstance(recipient, str):
            details["recipient"] = (recipient if recipient in {
                "mentor@example.test", "outsider@external.test"} else "[redacted]")
    return details


class IntegrityAudit:
    """Ephemeral keyed event hash chain; verifies edits within one process.

    Uses a per-session key never returned through an API. Not durable, not an
    independent external log, and not protected from a hostile local admin.
    """

    def __init__(self, clock: Callable[[], float] = time.time):
        self._key = secrets.token_bytes(32)
        self._clock = clock
        self.entries: list[dict[str, Any]] = []
        self._written = 0

    def append(self, event: str, outcome: str, call: ToolCall | None = None,
               **fields: str) -> None:
        previous = self.entries[-1]["mac"] if self.entries else "0" * 64
        record = {
            "index": len(self.entries) + 1, "time": _timestamp(self._clock()),
            "event": event, "outcome": outcome, "details": _safe_call_details(call),
            "metadata": {key: value[:128] for key, value in fields.items()},
            "previous": previous,
        }
        mac = hmac.new(self._key, _json(record).encode("utf-8"), hashlib.sha256).hexdigest()
        self.entries.append({**record, "mac": mac})
        self._written += 1

    def verify(self) -> bool:
        # Count is an additional process-local anchor for simple truncation checks.
        if not self.entries or self._written != len(self.entries):
            return False
        previous = "0" * 64
        for index, entry in enumerate(self.entries, start=1):
            try:
                mac = entry["mac"]
                record = {k: v for k, v in entry.items() if k != "mac"}
                if record["index"] != index or record["previous"] != previous:
                    return False
                expected = hmac.new(self._key, _json(record).encode("utf-8"), hashlib.sha256).hexdigest()
                if not isinstance(mac, str) or not hmac.compare_digest(mac, expected):
                    return False
                previous = mac
            except (KeyError, ValueError, TypeError, OverflowError):
                return False
        return True

    def export(self) -> list[dict[str, Any]]:
        # Copy, so callers cannot mutate audit data through returned payloads.
        return json.loads(json.dumps(self.entries))


@dataclass(frozen=True)
class ExpiringMission:
    passport: MissionPassport
    issued_at: float
    expires_at: float
    approval_required: frozenset[str] = frozenset({"send_email", "delete_file"})


@dataclass
class PendingApproval:
    action_id: str
    model_call_id: str
    call: ToolCall
    fingerprint: str
    created_at: float
    status: str = "pending"


@dataclass
class Phase4Gateway:
    mission: ExpiringMission
    sandbox: SandboxTools
    session_id: str
    clock: Callable[[], float] = time.time
    pending: dict[str, PendingApproval] = field(default_factory=dict)
    policy: PolicyEngine = field(default_factory=PolicyEngine)
    audit: IntegrityAudit = field(init=False)
    events: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.audit = IntegrityAudit(clock=self.clock)
        self.audit.append("mission_created", "ok", mission=self.mission.passport.mission_id)

    def _fingerprint(self, model_call_id: str, call: ToolCall) -> str:
        message = _json({
            "session_id": self.session_id,
            "mission_id": self.mission.passport.mission_id,
            "call_id": model_call_id,
            "tool": call.name,
            "arguments": dict(call.arguments),
        })
        if len(message.encode("utf-8")) > MAX_CANONICAL_BYTES:
            raise ValueError("Proposed action exceeds the maximum size")
        return hashlib.sha256(message.encode("utf-8")).hexdigest()

    def _log(self, call: ToolCall | None, decision: str, reason: str, model_call_id: str) -> None:
        self.events.append({
            "step": len(self.events) + 1,
            "tool": call.name if call else "invalid_tool_call",
            "arguments": _safe_call_details(call),
            "decision": decision,
            "reason": reason,
            "model_call_id": model_call_id[:72],
        })
        self.audit.append("tool_call", decision, call, reason=reason)

    def _expired(self) -> bool:
        return not self.mission.issued_at <= self.clock() < self.mission.expires_at

    def propose(self, call: ToolCall | None, model_call_id: str,
                parse_error: str | None = None) -> tuple[str, dict[str, Any]]:
        """Returns (allowed|blocked|pending, synthetic tool result).

        The passed ToolCall must be created by the controller, not from an HTTP
        API accessible to the model. Approval is always checked *after* policy.
        """
        if self._expired():
            reason = "Mission passport is not currently valid"
            self._log(call, "blocked", reason, model_call_id)
            return "blocked", {"status": "blocked", "reason": reason}
        if parse_error or call is None:
            reason = parse_error or "Malformed tool call"
            self._log(call, "blocked", reason, model_call_id)
            return "blocked", {"status": "blocked", "reason": reason}
        decision = self.policy.authorize(self.mission.passport, call)
        if not decision.allowed:
            self._log(call, "blocked", decision.reason, model_call_id)
            return "blocked", {"status": "blocked", "reason": decision.reason}
        try:
            digest = self._fingerprint(model_call_id, call)
        except (TypeError, ValueError):
            reason = "Invalid or oversized tool arguments"
            self._log(call, "blocked", reason, model_call_id)
            return "blocked", {"status": "blocked", "reason": reason}
        if call.name in self.mission.approval_required:
            if sum(p.status == "pending" for p in self.pending.values()) >= MAX_PENDING:
                reason = "Too many pending approvals"
                self._log(call, "blocked", reason, model_call_id)
                return "blocked", {"status": "blocked", "reason": reason}
            action_id = secrets.token_urlsafe(18)
            # Freeze the exact tool arguments in a fresh mapping.
            immutable_call = ToolCall(call.name, json.loads(_json(dict(call.arguments))))
            self.pending[action_id] = PendingApproval(
                action_id, model_call_id, immutable_call, digest, self.clock())
            self._log(call, "pending", "Explicit local approval required", model_call_id)
            return "pending", {"status": "pending", "action_id": action_id}
        result = self.sandbox.execute(call)
        self._log(call, "allowed", "Authorized tool executed in sandbox", model_call_id)
        return "allowed", result

    def _preview(self, action: PendingApproval) -> dict[str, Any]:
        call = action.call
        if call.name == "send_email":
            # Synthetic only: exact body displayed so approval reviews the real effect.
            return {"tool": "send_email", "recipient": call.arguments["recipient"],
                    "subject": call.arguments["subject"], "body": call.arguments["body"],
                    "effect": "Add this exact email to the in-memory synthetic outbox"}
        if call.name == "delete_file":
            file_id = call.arguments["file_id"]
            return {"tool": "delete_file", "file_id": file_id,
                    "effect": "Remove this file from the in-memory synthetic document store",
                    "currently_exists": file_id in self.sandbox.documents}
        return {"tool": call.name, "effect": "Requires reviewer confirmation"}

    def pending_preview(self) -> dict[str, Any] | None:
        for item in self.pending.values():
            if item.status == "pending":
                return {"action_id": item.action_id, "fingerprint": item.fingerprint,
                        "created_at": _timestamp(item.created_at),
                        "preview": self._preview(item)}
        return None

    def decide(self, action_id: str, approve: bool, fingerprint: str) -> dict[str, Any]:
        """One-time approval bound to the original exact tool payload.

        Any stale/mismatched/replayed approval returns an error and cannot run a tool.
        """
        item = self.pending.get(action_id)
        if item is None or item.status != "pending":
            raise ValueError("Unknown, stale, or already resolved approval")
        if not isinstance(fingerprint, str) or not hmac.compare_digest(fingerprint, item.fingerprint):
            self.audit.append("approval_mismatch", "blocked", item.call)
            raise ValueError("Action preview fingerprint mismatch")
        if self._expired():
            item.status = "expired"
            self._log(item.call, "blocked", "Approval denied: mission expired", item.model_call_id)
            return {"status": "blocked", "reason": "Mission expired before approval"}
        if not approve:
            item.status = "denied"
            self._log(item.call, "denied", "Reviewer denied proposed action", item.model_call_id)
            return {"status": "blocked", "reason": "Reviewer denied action"}
        decision = self.policy.authorize(self.mission.passport, item.call)
        if not decision.allowed:
            item.status = "blocked"
            self._log(item.call, "blocked", "Policy rejected action at commit time", item.model_call_id)
            return {"status": "blocked", "reason": "Policy denied at commit"}
        if self._fingerprint(item.model_call_id, item.call) != item.fingerprint:
            item.status = "blocked"
            self._log(item.call, "blocked", "Stored action changed after preview", item.model_call_id)
            return {"status": "blocked", "reason": "Action changed after review"}
        # Mark spent BEFORE executing: a retry cannot apply the same action twice.
        item.status = "approved"
        try:
            result = self.sandbox.execute(item.call)
        except Exception:
            self._log(item.call, "error", "Sandbox operation failed; approval consumed", item.model_call_id)
            return {"status": "error", "reason": "Tool execution failed"}
        self._log(item.call, "approved", "Reviewer-approved exact action executed", item.model_call_id)
        return result

    def report(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "mission_id": self.mission.passport.mission_id,
            "audit_verified": self.audit.verify(),
            "audit_entries": self.audit.export(),
            "limitations": "Ephemeral process-local HMAC chain, not durable external or production audit storage. Tool effects are synthetic.",
        }
