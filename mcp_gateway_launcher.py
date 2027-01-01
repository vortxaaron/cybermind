"""Run the protected CyberMind MCP server over local stdio."""
from cybermind_mcp.gateway import mcp

if __name__ == "__main__":
    mcp.run(transport="stdio")
