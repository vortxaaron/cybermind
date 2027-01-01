"""Run the protected MissionLock MCP server over local stdio."""
from missionlock_mcp.gateway import mcp

if __name__ == "__main__":
    mcp.run(transport="stdio")
