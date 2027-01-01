# MissionLock v0.6C Demo Edition — Release Notes

## Goal

Replace the narrow MCP reviewer dashboard with a presentation-ready end-to-end security demonstration. Preserve the independent local MCP gateway, trace-enabled real-LLM adapter and one-time human approvals. Reuse Phase 2–5 research engines without presenting scripted results as live-model performance.

## Added

- One responsive **Demo Studio** dashboard at `http://127.0.0.1:8001/mcp-dashboard`.
- **Mission Overview**: trusted mission, attacker-controlled data, tool call and gateway decision architecture.
- **Phase 2–3 Attack Lab**: 12 synthetic cases, payload previews, side-by-side execution traces and task outcomes.
- **MCP Interaction Playback**: live tool/model timeline, event detail, previous/next/play controls, final agent response and gateway audit.
- **v0.6C Human Approval**: exact-action previews, approval/denial queue, fingerprint binding and approval history.
- **Phase 5 Benchmark UI**: quick/full offline suites, repeated experiments, paired bar charts, content-integrity disclosure, JSON export and client-only import of saved reports.
- Reviewer-authenticated `GET /api/studio/scenarios`, `POST /api/studio/compare`, `POST /api/studio/benchmark`.
- Visibility of Agent process failures that occur before a trace file is created.
- Additional API and dashboard regression tests.

## Removed (former v0.6D work)

- Docker Compose stack and Dockerfile
- Private HTTP backend adapter and Docker secret generator
- Container network isolation probe and corresponding tests
- Network-backend mode in the MCP gateway and Agent CLI
- The combined v0.6C/v0.6D guide and isolation claims

## Validation performed

- 136 automated tests passed; 1 official MCP SDK integration test skipped in this environment.
- API comparison and 5-case benchmark exercised using FastAPI's test client.
- Dashboard JavaScript parsed with Node.js; HTML element IDs and JavaScript references verified.
- No saved approval database, local API keys or trace logs packaged.

## Cautions

- The new dashboard contains **two different experimental environments**: Phase 3 scripted sandbox comparisons, and actual MCP gateway execution with mock/live Agent. Their metrics are not pooled.
- A scripted offline Agent does not measure true LLM prompt-injection susceptibility.
- Local stdio MCP is **not a process, credential, or network isolation boundary** against an Agent that has other OS capabilities.
- Actual MCP wire protocol and operating-system compatibility must be verified on the development machine with the MCP SDK installed.
