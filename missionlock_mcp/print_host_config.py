"""Print a platform-correct MCP host registration snippet for the local gateway."""
from __future__ import annotations
import json
import sys
from pathlib import Path


def config() -> dict:
    launcher = Path(__file__).resolve().parent.parent / "mcp_gateway_launcher.py"
    return {
        "mcpServers": {
            "missionlock": {
                "command": sys.executable,
                "args": [str(launcher)],
            }
        }
    }


def main():
    print(json.dumps(config(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
