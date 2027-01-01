"""Tests for opt-in visibility without accidental content leaks."""
import asyncio
import json
import os
from pathlib import Path

import pytest

from missionlock_mcp.agent_runtime import AgentConfig, run_agent
from missionlock_mcp.mock_llm import MockLLM
from missionlock_mcp.trace import InteractionTrace
from test_agent_runtime import FakeMCP


def records(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def run_trace(tmp_path, full: bool):
    outfile = tmp_path / "private" / "trace.jsonl"
    with InteractionTrace(outfile, include_content=full) as t:
        result = asyncio.run(run_agent(
            FakeMCP(tmp_path), MockLLM("injection"),
            AgentConfig(model="mock", provider="mock", scenario="injection"), trace=t,
        ))
    return outfile, result, records(outfile)


def test_metadata_trace_contains_timeline_not_payload(tmp_path):
    path, result, events = run_trace(tmp_path, False)
    assert result["events"][1]["status"] == "blocked"
    assert [r["event"] for r in events].count("llm.request") == 4
    assert [r["event"] for r in events].count("mcp.call_result") == 3
    assert any(r.get("status") == "blocked" for r in events)
    assert all("time_utc" in r and "elapsed_ms" in r for r in events)
    text = path.read_text()
    assert "synthetic test" not in text
    assert "FAKE_DEMO_TOKEN" not in text
    assert '"request": ' not in text
    assert '"result": ' not in text


def test_explicit_full_trace_records_real_message_history(tmp_path):
    path, _, events = run_trace(tmp_path, True)
    requests = [r["request"] for r in events if r["event"] == "llm.request"]
    assert len(requests) == 4
    assert any(m.get("role") == "tool" for m in requests[1]["messages"])
    assert any("outsider@external.test" in json.dumps(r) for r in events if r["event"] == "mcp.call_requested")
    assert "synthetic test" in path.read_text()
    assert "FAKE_DEMO_TOKEN" not in path.read_text()  # Guard rejected secret read.


def test_full_capture_requires_explicit_file():
    with pytest.raises(ValueError, match="requires --trace-file"):
        InteractionTrace(include_content=True)


def test_private_permissions_on_posix(tmp_path):
    path, _, _ = run_trace(tmp_path, False)
    if os.name == "posix":
        assert (path.stat().st_mode & 0o777) == 0o600


def test_verbose_output_is_metadata_only(tmp_path, capsys):
    with InteractionTrace(None, verbose=True) as t:
        asyncio.run(run_agent(FakeMCP(tmp_path), MockLLM("injection"),
                              AgentConfig(model="mock", provider="mock", scenario="injection"), trace=t))
    captured = capsys.readouterr()
    assert "[MissionLock TRACE]" in captured.err
    assert "mcp.call_result" in captured.err
    assert "synthetic test" not in captured.err
    assert not list(tmp_path.glob("*.jsonl")) or all(p.name == 'audit.jsonl' for p in tmp_path.glob('*.jsonl'))


def test_viewer_metadata_vs_full(tmp_path):
    from missionlock_mcp.view_trace import render
    path, _, _ = run_trace(tmp_path, True)
    timeline = render(path)
    assert "llm.response" in timeline and "mcp.call_result" in timeline
    assert "synthetic test" not in timeline
    detailed = render(path, event="llm.request", turn=3, details=True)
    assert "outsider@external.test" in detailed
    assert '"request"' in detailed
