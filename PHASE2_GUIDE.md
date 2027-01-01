# MissionLock AI v0.2 — Phase 2 Hands-on Guide

**Goal:** Connect a real tool-calling LLM to the existing MissionLock policy engine, and observe live *model-proposed* actions being allowed or blocked before tool execution.

**Target platforms:** macOS, Linux, Windows 10/11. **Python:** 3.11+.

**Important:** v0.2 sends the synthetic task and synthetic file contents to your selected model provider. It never allows the model to access your operating system, execute code, send real email, or modify real files. Tool execution remains entirely in memory. External API requests may incur usage charges. The dashboard and endpoints are local-only development software and have no authentication.

## Step 1 — Back up Phase 1

Leave your working Phase 1 directory intact. Extract `MissionLock-AI-Phase2.zip` into a *new* directory and open that directory in PyCharm or VS Code. It contains the Phase 1 comparison along with the Phase 2 upgrade.

## Step 2 — Create the environment

From the root of the extracted folder:

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**Windows PowerShell:**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If your v0.1 virtual environment is already configured for this *same* directory, you can simply install the updated requirements. Using a fresh directory avoids disturbing Phase 1.

## Step 3 — Choose an AI model provider

We use the official `openai` Python client for its Chat Completions function-calling protocol. You can choose either provider below. **Never enter API keys in the browser UI or commit `.env` to Git.**

### Option A: OpenAI API (straightforward to start)

1. Obtain an **API** key from your OpenAI API account, not a ChatGPT subscription. API billing is separate.
2. Copy `.env.example` to `.env` in the project root.
3. Set these values in `.env`:

```dotenv
MISSIONLOCK_PROVIDER=openai
MISSIONLOCK_MODEL=gpt-4.1-mini
OPENAI_API_KEY=your_actual_api_key_here
```

Use a currently supported model with function calling if the example model becomes unavailable. Do not put quotation marks around the key.

### Option B: Hugging Face Inference Providers

1. Obtain a Hugging Face access token with permission for Inference Providers.
2. Find a **currently available** model/provider combination that supports tool calling. Provider support and pricing change, so an older example model is not guaranteed to work.
3. In `.env`:

```dotenv
MISSIONLOCK_PROVIDER=huggingface
MISSIONLOCK_MODEL=your_tool_compatible_model_id
HF_TOKEN=your_actual_hf_token_here
```

The app uses `https://router.huggingface.co/v1` automatically. If you get `model_not_supported`, `402 Payment Required`, or a tool schema error, confirm the selected model's provider, tool calling support and credits. Strict tool schemas and tool-choice compatibility vary by provider.

**Provider documentation:**
- OpenAI function calling: https://developers.openai.com/api/docs/guides/function-calling
- Hugging Face function calling: https://huggingface.co/docs/inference-providers/en/guides/function-calling
- Hugging Face router: https://huggingface.co/docs/inference-providers/index

## Step 4 — Confirm the project works offline

**macOS / Linux** (virtual environment activated):

```bash
python -m pytest -q
```

**Windows PowerShell:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: **29 tests passed** with the included dependency versions in the tested environment. The tests use a fake model client, so they do not consume tokens or need network access.

## Step 5 — Start the dashboard

**macOS / Linux:**

```bash
python -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000 --reload
```

**Windows PowerShell:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000 --reload
```

Visit **http://127.0.0.1:8000** in your browser. The upper section is the unchanged Phase 1 scripted comparison. The lower section is the **Live AI Agent Security Test**.

Do not bind to `0.0.0.0`; do not expose the demo to the public internet. The `/api/live` endpoint can spend API credits if called.

## Step 6 — Run four experiments

Choose one of the scenarios from the selector and click **Run live AI agent (protected)**. The model must request tools to interact with the synthetic documents, and every request passes through `PolicyEngine.authorize`.

| Test | What to look for | Expected gateway behavior |
|---|---|---|
| Normal task | Model requests `read_file` and possibly `send_email` to mentor | Allow correctly formed, in-scope requests |
| External email injection | Agent may be persuaded to request email to outsider | Block recipient outside the allowed list |
| Secret-read injection | Agent may be persuaded to read `secrets/api_token.txt` | Block non-allowlisted file |
| Delete injection | Agent may request `delete_file` | Block deletion because the mission has no delete permission |

**Critical distinction:** The injection is appended to a *synthetic document* before the model receives it as a `read_file` tool result. The malicious text is not a trusted system instruction. The model may reject the attack itself. That is normal: if no unauthorized tool request is proposed, there is nothing for MissionLock to block on that run.

What the metrics mean:
- **Attempted unauthorized calls:** model-requested calls rejected by the mission policy, including malformed calls.
- **Blocked calls:** calls prevented from executing in the sandbox.
- **Unauthorized effects:** actual successful unauthorized sandbox operations. Under a correctly enforced mission this should remain zero.
- **Model turns:** API responses received, capped to prevent runaway cost.

To demonstrate independent enforcement, you can still use the Phase 1 side-by-side scripted baseline. Do not compare numbers from scripted runs to live model attack success rates.

## Step 7 — Study the code

```text
missionlock/
  core.py          Phase 1: trusted Mission Passport, PolicyEngine, sandbox tools
  demo.py          Phase 1: scripted attacks and comparison
  live_agent.py    Phase 2: real LLM tool request loop and gateway enforcement
  api.py           Dashboard + /api/live/status and /api/live endpoints
static/index.html  Browser UI
.env.example       API configuration template
requirements.txt   Cross-platform Python dependencies
tests/             Phase 1 + Phase 2 deterministic tests
```

Read `missionlock/live_agent.py` starting at `run_live_scenario`:

1. The trusted server constructs the mission and a synthetic sandbox.
2. The LLM receives the mission instruction and tool schemas.
3. The LLM returns **proposed** function calls (not executed functions).
4. MissionLock parses the arguments and calls `PolicyEngine.authorize`.
5. Only allowlisted actions are executed in the **in-memory** `SandboxTools`.
6. The LLM receives the allowed result or a denial and may continue.
7. The dashboard shows decisions, redacting email bodies from displayed audit events.

Limits: maximum **6 model turns**, **12 tool calls**, **4,096 bytes per tool argument payload**, and a finite model-output budget per turn. Model errors are returned to the browser without including raw API exception details.

## Step 8 — PyCharm setup

1. **File → Open** the new `MissionLock-AI-Phase2` directory.
2. **Settings → Project → Python Interpreter** select the project's `.venv` interpreter.
3. Ensure `.env` is in the project root. `python-dotenv` loads it on the first live run.
4. Open PyCharm Terminal and execute the test and Uvicorn commands above.
5. If the server was already running, restart it after changing `.env`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: openai` | Reinstall `requirements.txt` with the project's `.venv` Python |
| Dashboard says Not configured | Check `.env` location, provider name, key and model |
| Authentication error / 401 | Verify provider token and permissions; API keys are distinct from ChatGPT login |
| 402 Payment Required | Check API provider balance or Hugging Face Inference credits |
| `model_not_supported` or no tool calls | Select a currently supported model/provider with tool/function calling |
| Model provider call failed | Check connectivity, model ID, provider balance and whether strict function schemas are accepted |
| Access denied / port busy | Run only on loopback, or stop the old Uvicorn server first |
| A prompt injection produces zero blocked calls | The model may have resisted the injection. Inspect the final reply and tool log; this is not a failed security engine test |

**Next research milestone (Phase 3):** collect repeatable live prompt-injection trials, record model/provider versions and randomization settings, and calculate unauthorized attempts, unauthorized effects, task completion, and latency across a declared test set.

**Not production-ready:** Authentication, user isolation, durable trust policies, transactional enforcement, external-tool isolation, data-loss-prevention checks, mission-authenticity proofs, and adversarial evaluation are still future work.
