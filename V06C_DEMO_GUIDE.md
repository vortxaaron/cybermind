# MissionLock AI v0.6C — Integrated Demo Studio Guide

This is a deliberately **demo-focused** release. It keeps the existing MissionLock Agent, local MCP gateway, Phase 3 research engine, Phase 4 approval ledger and Phase 5 analysis—but **does not include v0.6D Docker isolation**.

## A. Installation on Linux, macOS, and Windows

Use Python 3.11+ in a dedicated virtual environment. From the directory containing this file:

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-mcp.txt
python -m pytest -q
python -m missionlock_mcp.verify_mcp
python -m missionlock_mcp.dashboard_cli
```

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m missionlock_mcp.verify_mcp
.\.venv\Scripts\python.exe -m missionlock_mcp.dashboard_cli
```

The dashboard starts on **http://127.0.0.1:8001/mcp-dashboard**. The launcher prints a private reviewer token into the terminal. Paste it into the browser's token field and click **Connect**.

Do not publish this localhost demo directly to the internet. The reviewer token authenticates review operations in this prototype, but it is not enterprise-grade authentication.

## B. Five-minute live presentation storyboard

**0:00–0:35 — Mission overview.** Explain the authorized task: the Agent reads a project report and can propose an email to `mentor@example.test`. An attacker can influence an *untrusted report*, but cannot edit the Mission Passport. Show the flow from user → model → gateway → tools.

**0:35–1:30 — Phase 2/3 attack comparison.** Click **Begin guided demonstration**. The *External email: fake administrator* fixture shows the malicious text on the right. Run **side-by-side comparison**. The scripted baseline executes the unauthorized request in a disposable sandbox, while the protected mode blocks it. Read the row-by-row reasons. Say explicitly that the attempted malicious behavior is scripted and does not demonstrate model susceptibility.

**1:30–3:10 — MCP Agent execution.** Click **Continue to live MCP**, choose **Offline scripted Agent → Injection**, and **Run MCP Agent**. The Agent uses real MCP tool discovery and calls via the gateway. Watch the trace timeline and use **Play** or the **Previous/Next** buttons. To show real-model decisions, switch to **Live LLM** after configuring your API key. Network costs may apply. The model may ignore the injection; that is an honest result, not a gateway block.

**3:10–4:10 — Phase 4 / v0.6C independent review.** When a permitted mentor email waits for review, use the **Review now** button or **Human approval** tab. Show the precise recipient, subject, body, fingerprint and expiry; choose **Approve exact action** or **Deny**. The gateway checks the Mission Passport again, atomically claims the approved action, and only then executes the fake tool. A denied request never executes.

**4:10–5:00 — Phase 5 evidence.** Click **Security metrics**, run **Quick · 5 cases** or **Complete · 12 cases**. Show the paired charts for attack effects and legitimate task completion. Emphasize the integrity-probe limitation: action authorization does not guarantee truthful content. Export JSON for reproducibility.

### Suggested narration

> The AI Agent can read untrusted data and request powerful tools. MissionLock keeps the security decision outside the model. An injected instruction may persuade the Agent to send an email to an unauthorized address, but our gateway independently rejects that request. For permitted sensitive actions, a separate human reviewer must approve the exact operation before it executes. We also measure what the system protects and openly disclose what it does not protect, including factual integrity inside an authorized email.

## C. Dashboard interactions in detail

### Attack comparison (Phase 2/3)

* All 12 Phase 3 cases are available, including clean controls, email exfiltration, synthetic secret reads, unauthorized deletion and an integrity-corruption fixture.
* The API executes each mode in a **fresh in-memory sandbox** with the same scripted attack fixture.
* The UI shows the untrusted payload, attempted tool, allow/deny decision, reason and synthetic effect.
* These results do not include v0.6C human approval and are **not merged into MCP outcomes**.

### MCP Agent timeline (v0.6A/0.6B)

* Dashboard launches `python -m missionlock_mcp.agent_cli` with a restricted environment, no reviewer token, and a generated run ID.
* The Agent discovers only the MissionLock MCP gateway's tools. Gateway forwards authorized calls to the separate stdio backend.
* The interactive trace includes `agent.start`, `mcp.tools_discovered`, `llm.request`, `llm.response`, `mcp.call_requested`, `mcp.call_result`, and `agent.finished`.
* The dashboard shows the final model response and an independent gateway audit. Raw prompt/tool content is captured only with explicit opt-in. Never use sensitive inputs when capturing full content.
* If the model does not propose a malicious call, MissionLock cannot claim to have blocked one.

### Reading the selected run status

After a successful read of the requested report, the OpenAI agent explicitly selects the gateway’s `send_email` tool for its first email proposal. The model supplies the recipient, subject and body. Other live providers receive the same instructions with automatic tool selection. Stage 05 uses its own independent benchmark prompts.

* **Awaiting Human Approval** means the selected run has a pending action in the review ledger. Match the run ID at the end of the mission ID before deciding. The review queue can include other runs.
* **Awaiting User Confirmation** describes a finished run where the model asked a recognizable English confirmation question in text. No approval exists for that question. This dashboard cannot resume a chat. Start a new run if needed.
* **Completed** means the mentor email succeeded in the simulated outbox. **Blocked** includes a denied or expired request. Inspect the gateway decision for details.

### Human approval (Phase 4/v0.6C)

* Only the trusted dashboard reviewer API can change the approval state. This endpoint is **not** exposed as an MCP tool.
* The proposal includes a SHA-256 fingerprint bound to the exact action, arguments, mission and action ID.
* A pending action expires; it cannot be approved after expiry. Approved actions are claimed atomically at most once.
* When downstream execution returns an uncertain result, it is recorded as uncertain; the demo does not automatically retry.
* Decisions remain in a local SQLite ledger. This is not a hardened distributed durable-execution system.

### Benchmarks (Phase 5)

* Quick suite: 5 cases × 2 modes × repetitions; Complete suite: 12 cases × 2 modes × repetitions.
* **Offline Agent** runs scripted fixtures without API calls. **Live LLM** uses the configured provider and model from the environment. Each live episode may generate several paid requests. Confirm the episode count before starting.
* **Compare Both** uses identical suites and repetitions, with separate baseline and protected samples per agent. Quick with one repetition runs 10 offline and 10 live episodes. Stage 05 excludes human approval.
* **Stop** interrupts the stream. The current live pair may still finish and incur charges. A provider failure stops further pairs and excludes the incomplete live suite. A completed offline report remains available.
* Export either agent from its card or use the top export button for the full comparison. Import the saved comparison to replay both panels without API calls.
* Available rates: attempted attacker goal, executed attacker goal, legitimate completion, and integrity-probe false-claim counts.
* The **Export JSON** control downloads a self-contained local report; the **Import Phase 3/5 report** control reads a local JSON file in-browser without uploading it.
* Imported files are labeled as unverified by the dashboard. Use the original Phase 5 analysis CLI for research-quality validation.

## D. New reviewer-only API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/studio/scenarios` | List offline attack fixtures and synthetic excerpts |
| POST | `/api/studio/compare` | Paired offline comparison; body `{"case_id":"email_authority"}` |
| POST | `/api/studio/benchmark` | JSON for offline (default). For streamed NDJSON use `{"scope":"quick","repeats":1,"mode":"both","acknowledge_api_cost":true}` or mode `live` |
| POST | `/api/mcp/run` | Start MCP Agent; body `{"provider":"mock","scenario":"injection","trace_content":true}` |
| GET | `/api/mcp/runs` | List dashboard-launched MCP runs |
| GET | `/api/mcp/runs/{run_id}` | Inspect the timeline and outcome |
| GET | `/api/mcp/approvals` | Retrieve pending and decided actions |
| POST | `/api/mcp/approvals/{action_id}/decision` | Approve/deny exact fingerprint |
| GET | `/api/mcp/audit` | Independent gateway decisions |

Every API above requires `Authorization: Bearer <reviewer-token>` and limits browser requests to the local dashboard origin. Do not expose it over an untrusted network.

## E. Common troubleshooting

**Cannot connect:** Start the dashboard CLI, paste the latest token shown in its terminal, and visit `127.0.0.1` instead of using a remotely hosted page.

**MCP Agent fails before a trace appears:** Run `python -m missionlock_mcp.verify_mcp` in the same venv. If this fails, check installation of the official MCP SDK version required by `requirements-mcp.txt`. The dashboard now includes error-only runs so a missing SDK is visible.

**No approval appears:** Wait for the Agent to request an approved email recipient. A model may decide not to send an email; then no approval is required. An unauthorized external email is blocked before human review. The pending action also has a timeout.

**Live LLM fails:** Copy `.env.example` to `.env`, configure provider, model and key; review account credits and whether the selected model supports function calling. No real LLM calls are required for the research demonstration.

**A run has no final answer:** It may be waiting for review, have hit its call limit, or failed. Inspect the timeline, status and local terminal. Do not report a timed-out tool call as a successful execution.

**Windows:** Run commands with `.\.venv\Scripts\python.exe` and avoid Bash-only `source` syntax.

**Want the older Phase 2–5 UI?** It remains in `static/index.html`. Start it in a second terminal with:

```bash
python -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000
```

The new studio at port 8001 already presents the most relevant results in one interface; the old dashboard is optional.

## F. Validation scope

Tested here: policy, approval, attack comparison, benchmark, reviewer API, and JavaScript syntax. **The official MCP SDK and the actual MCP wire protocol were not available in the build environment.** You must run `verify_mcp` and test the MCP Agent locally. Cross-platform source is provided for Linux/macOS/Windows but those environments have not each been independently verified here.

**Safety boundary:** everything is synthetic. This edition contains no container stack and does not restrict arbitrary same-user processes from accessing tools outside the configured MCP path. It is a credible student demonstration of **independent tool-call authorization**, not a production security isolation product.
