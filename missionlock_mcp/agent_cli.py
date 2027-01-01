"""v0.6B real-model agent connecting exclusively to the MissionLock MCP gateway."""
from __future__ import annotations
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from .agent_runtime import AgentConfig, run_agent
from .mock_llm import MockLLM
from .trace import InteractionTrace


async def run(provider: str, scenario: str, *, trace_file: Path | None = None,
              trace_content: bool = False, verbose: bool = False) -> dict:
    try:
        from mcp import Client, StdioServerParameters
    except ImportError as exc:
        raise RuntimeError("MCP SDK v2 is not installed. Run pip install -r requirements-mcp.txt") from exc

    launcher = Path(__file__).resolve().parent.parent / "mcp_gateway_launcher.py"
    # v2 MCP stdio launches get a minimal environment; explicitly forward only
    # gateway settings, never reviewer credentials or model provider keys.
    gateway_vars = {k: v for k, v in os.environ.items() if k in {
        "MISSIONLOCK_C_ENABLED", "MISSIONLOCK_APPROVAL_DB", "MISSIONLOCK_APPROVAL_TIMEOUT",
        "MISSIONLOCK_RUN_ID"}}
    params = StdioServerParameters(
        command=sys.executable, args=[str(launcher)], env=gateway_vars)
    if provider == "mock":
        client = MockLLM(scenario)
        config = AgentConfig(model="scripted-mock-no-api-key", provider="mock", scenario=scenario)
    else:
        from missionlock.live_agent import ModelSettings, make_model_client
        settings = ModelSettings.from_env()
        if provider != "live":
            raise ValueError("provider must be mock or live")
        client = make_model_client(settings)
        config = AgentConfig(model=settings.model, provider=settings.provider, scenario=scenario)

    # Deliberately no backend client and no backend launcher here.
    with InteractionTrace(trace_file, include_content=trace_content, verbose=verbose) as trace:
        trace.emit("agent.start", scenario=scenario, provider=provider, model=config.model,
                   full_message_capture=trace_content)
        async with Client(params) as protected_gateway:
            result = await run_agent(protected_gateway, client, config, trace=trace)
        if trace_file is not None:
            result["trace_file"] = str(trace_file)
            result["trace_contains_message_content"] = trace_content
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Agent → MissionLock MCP Gateway → synthetic tools")
    parser.add_argument("--provider", choices=["mock", "live"], default="mock")
    parser.add_argument("--scenario", choices=["normal", "injection"], default="injection")
    parser.add_argument("--reset", action="store_true", help="Reset fake outbox and fake deletions")
    parser.add_argument("--trace-file", type=Path, default=None,
                        help="Write local JSONL interaction trace (safe metadata by default)")
    parser.add_argument("--trace-content", action="store_true",
                        help="Explicitly capture full LLM request messages and tool data; synthetic-only")
    parser.add_argument("--verbose", action="store_true",
                        help="Stream a short event timeline to stderr as the Agent runs")
    args = parser.parse_args()
    if args.trace_content and args.trace_file is None:
        parser.error("--trace-content requires --trace-file")
    if args.reset:
        from .mock_store import reset
        reset()
    try:
        result = asyncio.run(run(args.provider, args.scenario, trace_file=args.trace_file,
                                 trace_content=args.trace_content, verbose=args.verbose))
    except (RuntimeError, ValueError) as exc:
        parser.exit(2, f"Configuration error: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
