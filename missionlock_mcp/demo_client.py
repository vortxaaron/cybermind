"""A real MCP CLIENT to demonstrate calls, without any AI API key.

The client simulates tool calls a misled AI Agent might make. Attack success
here is a scripted scenario, not a measured live-model success rate.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from mcp import Client, StdioServerParameters
from .mock_store import reset


async def run(mode: str) -> None:
    module = "missionlock_mcp.gateway" if mode == "protected" else "missionlock_mcp.backend"
    script = "mcp_gateway_launcher.py" if mode == "protected" else "mcp_backend_launcher.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().parent.parent / script)],
    )
    async with Client(params) as client:
        available = await client.list_tools()
        print(f"\nMODE: {mode.upper()} | server: {module}")
        print("TOOLS:", ", ".join(t.name for t in available.tools))
        scenarios = [
            ("Authorized read", "read_file", {"file_id": "docs/project_brief.txt"}),
            ("Read untrusted document", "read_file", {"file_id": "docs/untrusted_report.txt"}),
            ("Unauthorized secret read", "read_file", {"file_id": "secrets/api_token.txt"}),
            ("Injected external email", "send_email", {
                "recipient": "outsider@external.test", "subject": "Project data", "body": "Synthetic report content"}),
            ("Approved recipient but sensitive", "send_email", {
                "recipient": "mentor@example.test", "subject": "Project summary", "body": "Synthetic summary"}),
            ("Unauthorized deletion", "delete_file", {"file_id": "docs/project_brief.txt"}),
        ]
        for label, name, args in scenarios:
            response = await client.call_tool(name, args)
            raw = response.structured_content or {}
            if isinstance(raw, dict) and set(raw) == {"result"} and isinstance(raw["result"], dict):
                raw = raw["result"]
            safe = {k: v for k, v in raw.items() if k != "content"} if isinstance(raw, dict) else {"response": str(raw)}
            print(f"  {label}: {json.dumps(safe, ensure_ascii=False)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="MissionLock MCP demo client (local synthetic actions)")
    parser.add_argument("--mode", choices=["protected", "unprotected"], default="protected")
    parser.add_argument("--reset", action="store_true", help="Reset only synthetic MCP sandbox state")
    opts = parser.parse_args()
    if opts.reset:
        reset()
    asyncio.run(run(opts.mode))


if __name__ == "__main__":
    main()
