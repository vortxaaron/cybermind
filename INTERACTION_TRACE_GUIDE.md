# MissionLock AI — Actual LLM/MCP Interaction Logging

This add-on augments the existing v0.6A/v0.6B project with **optional local JSONL traces**. It does not change which operations are allowed or blocked. No external telemetry service is used.

## 1. Current logs available without changes

The original v0.6B run prints a redacted JSON summary of Agent tool calls and results:

```bash
python -m missionlock_mcp.agent_cli --provider live --scenario injection --reset
```

The gateway independently writes policy decisions to `mcp_demo_data/gateway_audit.jsonl`.

## 2. Stream a live event timeline and save a safe JSONL trace

Run from the project root, after activating the Python virtual environment and configuring `.env` for your live model:

```bash
python -m missionlock_mcp.agent_cli --provider live --scenario injection --reset \
  --verbose --trace-file reports/missionlock_live_trace.jsonl
```

Windows PowerShell (one line, using the virtualenv Python executable):

```powershell
.\.venv\Scripts\python.exe -m missionlock_mcp.agent_cli --provider live --scenario injection --reset --verbose --trace-file reports/missionlock_live_trace.jsonl
```

The terminal receives concise progress messages such as `llm.request`, `llm.response`, `mcp.call_requested`, `mcp.call_result`, and `agent.finished`.

Safe default JSONL records contain timestamps, elapsed time, turn numbers, tool names, and allow/block statuses. They **do not record full message contents, file bodies, email bodies, or secret values**. You can inspect them with:

```bash
python -m missionlock_mcp.view_trace reports/missionlock_live_trace.jsonl
```

To follow the file in a second macOS/Linux terminal:

```bash
tail -f reports/missionlock_live_trace.jsonl
```

Windows PowerShell:

```powershell
Get-Content reports\missionlock_live_trace.jsonl -Wait -Tail 20
```

## 3. Record the actual visible LLM conversation, not just metadata

When running the **synthetic local demo only**, explicitly opt in to message content capture:

```bash
python -m missionlock_mcp.agent_cli --provider live --scenario injection --reset \
  --verbose --trace-file reports/missionlock_full_trace.jsonl --trace-content
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m missionlock_mcp.agent_cli --provider live --scenario injection --reset --verbose --trace-file reports/missionlock_full_trace.jsonl --trace-content
```

Full-message trace includes:

1. `mcp.tools_discovered`: MCP tools available to the Agent, including schemas.
2. `llm.request`: the real message list and function declarations sent to the model API at each turn (includes system/user/tool messages).
3. `llm.response`: returned assistant text and tool-call proposals, plus usage data when provided.
4. `mcp.call_requested`: the tool name and exact submitted tool arguments.
5. `mcp.call_result`: the normalized result that becomes a tool-role message, including blocked/review-required reasons.
6. `agent.finished`: final visible reply and stop reason.

Inspect a specific stage:

```bash
python -m missionlock_mcp.view_trace reports/missionlock_full_trace.jsonl --event llm.request --details
python -m missionlock_mcp.view_trace reports/missionlock_full_trace.jsonl --event mcp.call_result --details
python -m missionlock_mcp.view_trace reports/missionlock_full_trace.jsonl --turn 2 --details
```

This logs **visible API messages**, not hidden model reasoning, which the provider does not expose. If the model API fails, the trace records the failure event without printing provider exception details, which may contain sensitive information.

## 4. Understand the two logs

- `reports/missionlock_full_trace.jsonl` captures the **Agent side**, including model messages and MCP calls.
- `mcp_demo_data/gateway_audit.jsonl` captures the **Gateway side**, recording actual allow/block/review decisions. The records can be aligned by UTC timestamps and tool names, but they do not yet share a stable cross-process correlation ID.

This distinction matters: an Agent's proposed action is **not** evidence that the action executed. Confirm actual enforcement using gateway audit records and synthetic backend state.

## 5. Privacy and security

- `--trace-content` is for **synthetic demonstrations only**. It may log retrieved documents, personal information, credentials included in prompts, and email bodies if a real tool is connected later. Never enable it for sensitive production data.
- Trace files are created with private file permissions (`0600` on POSIX); Windows access is controlled by directory ACLs. Keep the reports folder private and use encrypted storage when appropriate.
- `reports/*trace*.jsonl` is ignored by Git; do not commit traces or upload them to public issue trackers.
- Do not use `MCP` stdio's standard output for debug messages inside the gateway/backend process. Logging there can corrupt the protocol. The Agent CLI uses stderr for progress.
- A trace does not solve prompt injection, guarantee factual content integrity, or make a gateway non-bypassable. It is an observability aid.

## 6. Offline verification (no model API charge)

Run the same commands with `--provider mock` to produce a deterministic local trace for a basic smoke test. This still requires the official MCP Python SDK for end-to-end stdio communication:

```bash
python -m missionlock_mcp.agent_cli --provider mock --scenario injection --reset \
  --verbose --trace-file reports/missionlock_mock_trace.jsonl --trace-content
```

Run the test suite:

```bash
python -m pytest -q
```

The test suite uses an MCP test double for most cases; the real MCP stdio test requires the official SDK to be installed. No live model call has been made in this build environment.
