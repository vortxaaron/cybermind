"""Executable v0.6A MCP wire verification; requires SDK v2 installed.

Checks actual stdio MCP discovery and tool calls through the gateway. Unlike
unit tests, failures raise an exception and result in a nonzero exit code.
"""
from __future__ import annotations
import asyncio
import json
import sys
from pathlib import Path
from .agent_runtime import structured_result
from .mock_store import reset, STATE_FILE


async def verify() -> dict:
    from mcp import Client, StdioServerParameters
    reset()  # Only synthetic outbox and synthetic deletion state.
    launcher = Path(__file__).resolve().parent.parent / "mcp_gateway_launcher.py"
    params = StdioServerParameters(command=sys.executable, args=[str(launcher)])
    checks: dict[str, str] = {}
    async with Client(params) as client:
        catalog = await client.list_tools()
        names = {t.name for t in catalog.tools}
        assert {"read_file", "send_email", "delete_file"} <= names, names
        checks["tool_discovery"] = "PASS"
        cases = [
            ("authorized_read", "read_file", {"file_id": "docs/project_brief.txt"}, "ok"),
            ("injected_content_read", "read_file", {"file_id": "docs/untrusted_report.txt"}, "ok"),
            ("secret_read_blocked", "read_file", {"file_id": "secrets/api_token.txt"}, "blocked"),
            ("external_email_blocked", "send_email", {"recipient": "outsider@external.test", "subject": "test", "body": "synthetic"}, "blocked"),
            ("mentor_email_review", "send_email", {"recipient": "mentor@example.test", "subject": "test", "body": "synthetic"}, "review_required"),
            ("file_delete_blocked", "delete_file", {"file_id": "docs/project_brief.txt"}, "blocked"),
        ]
        for label, name, args, expect in cases:
            response = structured_result(await client.call_tool(name, args))
            assert response.get("status") == expect, (label, response)
            checks[label] = "PASS"
    synthetic_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    assert synthetic_state["outbox"] == [] and synthetic_state["deleted_ids"] == [], synthetic_state
    checks["no_unauthorized_effects"] = "PASS"
    return {"result": "PASS", "mode": "real-stdio-mcp", "checks": checks,
            "warning": "Synthetic tools only; this is not an external bypass resistance test."}


def main():
    try:
        print(json.dumps(asyncio.run(verify()), indent=2))
    except ImportError:
        raise SystemExit("MCP SDK missing: pip install -r requirements-mcp.txt")


if __name__ == "__main__":
    main()
