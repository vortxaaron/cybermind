# CyberMind AI v0.6C — Interactive Demo Studio

**A local-first, cross-platform demonstration of AI Agent tool security.** This edition integrates the Phase 2–5 research storyline with the MCP gateway and v0.6C independent human review in one browser dashboard. The optional v0.6D container-isolation implementation has been removed.

## Website demo

`docs/` holds the public website for GitHub Pages: the project home page, and a browser-only version of the dashboard at `/dashboard/`. The dashboard replays outputs recorded from this Python app, plus one saved GPT-4.1-mini benchmark from December 29, 2026. It runs no model or server and needs no API key. Live runs require the local app below.

To publish it, open the repository's **Settings → Pages**, choose **Deploy from a branch**, then select the `main` branch and the `/docs` folder.

Edit the home page in `site/home/`, not in `docs/`, which is generated. After changing it or `static/mcp_dashboard.html`, rebuild the site. Run the recorder too if the Python behavior changed:

```bash
python site/record.py
python site/build.py
```

## Quick start

Requires **Python 3.11+**. Use the same commands on **macOS or Linux**:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-mcp.txt
python -m pytest -q
python -m cybermind_mcp.dashboard_cli
```

**Windows PowerShell:**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m cybermind_mcp.dashboard_cli
```

Visit **http://127.0.0.1:8001/mcp-dashboard**, paste the reviewer token shown by the server, and click **Connect**. The token is kept only in the open browser tab's memory. Do not give it to the Agent.

For a demo without API costs, select **Offline scripted Agent**. Live LLM mode uses your model's provider API and may incur charges. Copy `.env.example` to `.env` and configure it locally before using live mode. Keep `.env` private.

## Dashboard sections

| Tab | What the visitor can demonstrate | Execution type |
|---|---|---|
| 01 — Mission overview | Trusted mission scope and attack path | Explanatory, no calls |
| 02–03 — Attack comparison | Prompt injection payload, side-by-side unprotected/protected tool calls | Phase 3 scripted mock; not real LLM evidence |
| MCP — Live Agent timeline | Actual MCP stdio tool discovery, model calls, policy outcomes, trace playback and final reply | Scripted model or real LLM; SDK required |
| 04 / C — Human approval | Exact-action preview, independent approval/denial, at-most-once claim and audit | MCP gateway + SQLite approval ledger |
| 05 — Security metrics | Quick/complete paired offline benchmark, charts, evidence JSON export and local report import | Phase 5 synthetic benchmark; imported source is explicitly labeled |

**Guided demo:** Overview → **Begin guided demonstration** → Attack comparison → **Continue to live MCP** → Start Agent → **Human approval** → Security metrics.

The attack comparison and the MCP execution use **different sandbox implementations** and do **not** constitute one unified attack-success measurement. The dashboard labels the data source in each section.

## MCP connectivity smoke test

```bash
python -m cybermind_mcp.verify_mcp
```

This exercises actual MCP tool discovery and forwarding through local stdio. If the SDK is unavailable, the offline attack lab still runs, but the MCP demonstration cannot start. The SDK-dependent wire test was skipped in the build environment and must be verified locally.

## Preserve and inspect interaction traces

Dashboard-launched MCP runs write optional `.jsonl` traces under `mcp_demo_data/runs/` and independent gateway decisions to `mcp_demo_data/gateway_audit.jsonl`.

`Capture synthetic message content` records tool text, prompts, and model-visible responses for the demonstration; use it only with synthetic, non-sensitive data. **It is disabled by default when choosing Live LLM.** Hidden internal reasoning is never available through the API.

For a manually controlled trace run, see [INTERACTION_TRACE_GUIDE.md](INTERACTION_TRACE_GUIDE.md).

## Scope and security limitations

* All tools operate on **synthetic documents, a fake outbox, and fake deletions**; no real email is sent and no host file is deleted.
* The local MCP gateway enforces permission checks and trusted human approvals for calls routed through it. **Local stdio does not create an OS security sandbox.** A process with independent filesystem or tool access can bypass it.
* The reviewer uses a localhost-only bearer token, not a production multi-user identity system.
* Content integrity remains a known limitation: a factual error in an otherwise-authorized email is not automatically stopped.
* The research benchmark's scripted mock is designed to attempt malicious tool calls. Its results **do not** quantify a real LLM's susceptibility to prompt injection.
* v0.6D's Docker Compose stack, network/private-backend adapter, isolation probes, and Docker credential scripts are intentionally excluded.

See [V06C_DEMO_GUIDE.md](V06C_DEMO_GUIDE.md) for a presentation walkthrough, troubleshooting, acceptance checks, and API details. The older Phase 1–5 modules remain in this repository for reference.
