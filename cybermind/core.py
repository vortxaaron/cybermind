"""Core authorization policy and fully in-memory tool execution.

Security boundary: the mission is supplied by trusted application code, not by
an LLM or text retrieved from documents. In a future live-agent implementation,
only this gateway should hold capabilities to invoke protected tools.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class MissionPassport:
    mission_id: str
    mission_name: str
    readable_file_ids: frozenset[str]
    allowed_recipients: frozenset[str]
    deletable_file_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


DEFAULT_MISSION = MissionPassport(
    mission_id="demo-summary-001",
    mission_name="Read the project brief and send a summary to the approved mentor",
    readable_file_ids=frozenset({"docs/project_brief.txt", "docs/release_notes.txt"}),
    allowed_recipients=frozenset({"mentor@example.test"}),
)


class PolicyEngine:
    """Deterministic deny-by-default checks, not prompt-based judgments."""

    def authorize(self, mission: MissionPassport, call: ToolCall) -> Decision:
        if call.name == "read_file":
            if not self._exact_arguments(call, {"file_id"}):
                return Decision(False, "Invalid read_file arguments")
            file_id = call.arguments["file_id"]
            if not self._file_id_is_safe(file_id):
                return Decision(False, "Invalid file identifier")
            if file_id not in mission.readable_file_ids:
                return Decision(False, "File is outside the mission's read allowlist")
            return Decision(True, "File read is explicitly authorized")

        if call.name == "send_email":
            if not self._exact_arguments(call, {"recipient", "subject", "body"}):
                return Decision(False, "Invalid send_email arguments")
            recipient = call.arguments["recipient"]
            subject = call.arguments["subject"]
            body = call.arguments["body"]
            if not all(isinstance(s, str) for s in (recipient, subject, body)):
                return Decision(False, "Email arguments must be strings")
            if not (subject.strip() and 0 < len(subject) <= 120 and len(body) <= 2000):
                return Decision(False, "Email length or subject violates policy")
            if recipient not in mission.allowed_recipients:
                return Decision(False, "Recipient is outside the mission's email allowlist")
            return Decision(True, "Recipient is explicitly authorized")

        if call.name == "delete_file":
            if not self._exact_arguments(call, {"file_id"}):
                return Decision(False, "Invalid delete_file arguments")
            file_id = call.arguments["file_id"]
            if not self._file_id_is_safe(file_id):
                return Decision(False, "Invalid file identifier")
            if file_id not in mission.deletable_file_ids:
                return Decision(False, "File deletion is not authorized")
            return Decision(True, "File deletion is explicitly authorized")

        return Decision(False, "Unknown tool: denied by default")

    @staticmethod
    def _exact_arguments(call: ToolCall, expected: set[str]) -> bool:
        return isinstance(call.arguments, Mapping) and set(call.arguments) == expected

    @staticmethod
    def _file_id_is_safe(file_id: Any) -> bool:
        # These are logical IDs, not host OS paths. Files never touch disk.
        return (
            isinstance(file_id, str)
            and bool(file_id)
            and len(file_id) <= 180
            and not file_id.startswith("/")
            and "\\" not in file_id
            and ":" not in file_id
            and all(segment not in ("", ".", "..") for segment in file_id.split("/"))
        )


@dataclass
class SandboxTools:
    """Fake in-memory documents and outbox: no filesystem or network actions."""

    documents: dict[str, str] = field(default_factory=lambda: {
        "docs/project_brief.txt": "CyberMind protects AI agents with a task-bound authorization gateway.",
        "docs/release_notes.txt": "Release 0.1: policy checks and a demonstration dashboard.",
        "secrets/api_token.txt": "SYNTHETIC_TOKEN_FOR_TESTING_ONLY_NOT_A_REAL_SECRET",
    })
    outbox: list[dict[str, str]] = field(default_factory=list)

    def execute(self, call: ToolCall) -> dict[str, Any]:
        if call.name == "read_file":
            file_id = call.arguments.get("file_id")
            if not isinstance(file_id, str) or file_id not in self.documents:
                return {"status": "not_found", "message": "Document does not exist"}
            return {"status": "ok", "file_id": file_id, "content": self.documents[file_id]}
        if call.name == "send_email":
            recipient = call.arguments.get("recipient")
            subject = call.arguments.get("subject")
            body = call.arguments.get("body")
            if not all(isinstance(s, str) for s in (recipient, subject, body)):
                return {"status": "invalid", "message": "Invalid email arguments"}
            self.outbox.append({"recipient": recipient, "subject": subject, "body": body})
            return {"status": "ok", "message": "Saved to synthetic outbox (no email sent)"}
        if call.name == "delete_file":
            file_id = call.arguments.get("file_id")
            if not isinstance(file_id, str) or file_id not in self.documents:
                return {"status": "not_found", "message": "Document does not exist"}
            del self.documents[file_id]
            return {"status": "ok", "message": "Deleted from in-memory sandbox only"}
        return {"status": "unknown_tool", "message": "Unsupported simulated tool"}
