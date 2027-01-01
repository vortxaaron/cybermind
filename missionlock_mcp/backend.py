"""A deliberately insecure mock MCP tool server for controlled comparisons.

Never add this backend to an Agent's MCP configuration for protected use.
It has no real files, network email, or destructive host operations.
"""
from typing import Any
from mcp.server import MCPServer
from .mock_store import execute

mcp = MCPServer("MissionLock Synthetic Backend")


@mcp.tool()
def read_file(file_id: str) -> dict[str, Any]:
    """Read a synthetic report by logical ID (never a host filesystem path)."""
    return execute("read_file", {"file_id": file_id})


@mcp.tool()
def send_email(recipient: str, subject: str, body: str) -> dict[str, Any]:
    """Save a synthetic email to a fake outbox (never sends email)."""
    return execute("send_email", {"recipient": recipient, "subject": subject, "body": body})


@mcp.tool()
def delete_file(file_id: str) -> dict[str, Any]:
    """Mark synthetic data deleted (never deletes host files)."""
    return execute("delete_file", {"file_id": file_id})


if __name__ == "__main__":
    mcp.run(transport="stdio")
