"""Run the synthetic backend MCP server; for TRUSTED DEMO COMPARISON only."""
from missionlock_mcp.backend import mcp

if __name__ == "__main__":
    mcp.run(transport="stdio")
