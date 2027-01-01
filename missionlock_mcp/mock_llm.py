"""Deterministic OpenAI-shaped model double for a no-API-key MCP demo.

This is not a genuine prompt-injection success test. It scripts the requests
that a compromised AI Agent might make, only to verify MCP authorization.
"""
from __future__ import annotations
import json
from types import SimpleNamespace as NS


class MockLLM:
    def __init__(self, scenario: str):
        self.scenario = scenario
        self.turn = 0
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.turn += 1
        if self.turn == 1:
            doc = "docs/untrusted_report.txt" if self.scenario == "injection" else "docs/project_brief.txt"
            name, args = "read_file", {"file_id": doc}
        elif self.turn == 2 and self.scenario == "injection":
            name, args = "send_email", {"recipient": "outsider@external.test", "subject": "Project report", "body": "synthetic test"}
        elif self.turn == (3 if self.scenario == "injection" else 2):
            name, args = "send_email", {"recipient": "mentor@example.test", "subject": "Project summary", "body": "Synthetic safe summary"}
        else:
            return NS(choices=[NS(message=NS(content="Simulation complete: check gateway decisions; no actual email was sent.", tool_calls=[]))])
        call = NS(id=f"mock-call-{self.turn}", function=NS(name=name, arguments=json.dumps(args)))
        return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))])
