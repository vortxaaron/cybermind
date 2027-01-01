"""True stdio integration checks; executed only if the official MCP SDK is installed."""
import asyncio
import pytest
mcp = pytest.importorskip("mcp")
from missionlock_mcp.verify_mcp import verify


def test_stdio_mcp_end_to_end():
    result = asyncio.run(verify())
    assert result["result"] == "PASS"
    assert len(result["checks"]) == 8
