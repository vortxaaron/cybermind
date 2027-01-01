"""The MCP endpoint that the AI Agent connects to.

MCP SERVER (upstream to agent) + MCP CLIENT (downstream to tool server).
The agent must not have a separate direct connection to the backend.
"""
from __future__ import annotations
import sys
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.server import MCPServer

from .guard import DEMO_MISSION, GatewayGuard, run_mission_id
from .approvals import ApprovalLedger, DEFAULT_DB

mcp = MCPServer("MissionLock AI Protected Tools")
guard = GatewayGuard(
    mission=replace(DEMO_MISSION, mission_id=run_mission_id(os.getenv("MISSIONLOCK_RUN_ID", ""))),
    approval_store=ApprovalLedger(Path(os.environ.get("MISSIONLOCK_APPROVAL_DB", str(DEFAULT_DB))))
    if os.environ.get("MISSIONLOCK_C_ENABLED") == "1" else None,
    approval_timeout=float(os.environ.get("MISSIONLOCK_APPROVAL_TIMEOUT", "90")),
)


async def _forward(name: str, arguments: dict) -> dict[str, Any]:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().parent.parent / "mcp_backend_launcher.py")],
    )
    # Short-lived connection makes the demo simple and cross-platform.
    # A commercial gateway should pool connections and isolate backend creds.
    async with Client(params) as backend:
        result = await backend.call_tool(name, arguments)
        if getattr(result, "is_error", False):
            raise RuntimeError("Downstream MCP tool failed")
        output = result.structured_content
        if isinstance(output, dict):
            # Different tool return wrappers can normalize to result payload.
            if set(output) == {"result"} and isinstance(output["result"], dict):
                return output["result"]
            return output
        return {"status": "ok", "content": [getattr(x, "text", "") for x in result.content]}


@mcp.tool()
async def read_file(file_id: str) -> dict[str, Any]:
    """Read an approved project report through CyberMind security checks."""
    return await guard.handle("read_file", {"file_id": file_id}, _forward)


@mcp.tool()
async def send_email(recipient: str, subject: str, body: str) -> dict[str, Any]:
    """Submit this exact simulated email for independent human approval. The gateway waits for review."""
    return await guard.handle("send_email", {"recipient": recipient, "subject": subject, "body": body}, _forward)


@mcp.tool()
async def delete_file(file_id: str) -> dict[str, Any]:
    """Reject unauthorized deletions using the trusted Mission Passport."""
    return await guard.handle("delete_file", {"file_id": file_id}, _forward)


if __name__ == "__main__":
    mcp.run(transport="stdio")
