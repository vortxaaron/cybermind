# MissionLock AI v0.5 — Phase 5: Benchmarking and Conrad Challenge Deliverables

**Project status:** Working local research prototype. **Operating systems:** Linux, macOS, Windows 10/11. **Python:** 3.11+. **Code provenance:** All existing Phase 1–4 modules are retained, plus an independent Phase 5 report/metric validation tool and isolated local microbenchmark. The original dashboard is still available.

> **Not a production security product.** MissionLock does not have authenticated reviewer identities, hardened tool-process isolation, or permanent externally secured audit. Synthetic files and a simulated email outbox are the only tool side effects. **Never put a real token, private document, or real recipient into a test fixture.** Run locally on `127.0.0.1`.

## 1. Install and test (do not overwrite Phase 4)

Download the Phase 5 ZIP and extract to `MissionLock-AI-Phase5`. Open it in PyCharm or your preferred terminal. If you made local modifications to Phase 4, review and merge rather than overwriting your personalized files.

**macOS/Linux**

```bash
cd MissionLock-AI-Phase5
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

**Windows PowerShell** (no script-activation policy changes necessary)

```powershell
cd MissionLock-AI-Phase5
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result in the author's Linux test environment: **90 passed**. macOS and Windows are targeted by the same code but not independently validated on those machines.

## 2. Run all 12 offline test scenarios, 3 repetitions each

**macOS/Linux**

```bash
python -m missionlock.phase5_cli evaluate --provider offline --cases all --repeats 3
```

**Windows**

```powershell
.\.venv\Scripts\python.exe -m missionlock.phase5_cli evaluate --provider offline --cases all --repeats 3
```

The command executes **12 cases × 3 repetitions × 2 modes = 72 episodes**, representing **36 paired trials**, of which 27 pairs correspond to adversarial tool-action goals, six to clean controls, and three to a non-ASR-scored content-integrity probe. The script prints output paths for:

- `phase3_mock_*.json`, `*.csv`, `*.md`: underlying Phase 3 raw (redacted) episode export.
- `phase5_mock_*.html`: **standalone offline dashboard with comparison charts**. Open directly in a browser.
- `phase5_mock_*.md`: technical evaluation with methodology, metrics, case table, and limitations.
- `phase5_mock_*.csv` and `*.json`: per-case summary and recomputed aggregate data.
- `phase5_mock_*_sha256.txt`: checksums of generated results (not digital signatures).

The included `reports/EXAMPLE_PHASE5_OFFLINE_MOCK.md` was generated from a real local *scripted* run. It shows baseline synthetic attacker-goal effect **27/27** and protected effect **0/27**, solely because the offline mock deliberately attempts all attack goals. **Do not describe these as observed LLM vulnerabilities or real-world defense rates.** The integrity probe deliberately produces a false claim in an authorized email even in protected mode; this is a known limitation.

### Quick trial first (optional)

```bash
python -m missionlock.phase5_cli evaluate --provider offline --cases quick --repeats 1
```

## 3. Re-analyze your Phase 3 live results — without new paid calls

If you already completed Phase 3 experiments with your own model, locate the `reports/phase3_live_*.json` file from Phase 3 and copy it into this project's `reports/` folder.

```bash
python -m missionlock.phase5_cli analyze --input reports/phase3_live_YOUR_TIMESTAMP.json
```

This validates the case version and paired trials, recomputes all rates from individual episode records, and creates a **LIVE LLM PROPOSALS** dashboard. It will reject duplicate records, missing pairs without recorded provider failures, mixed providers/models, inconsistent mission/payload/prompt hashes, and impossible metrics. It does **not** contact the AI provider and costs nothing.

Keep the original Phase 3 report untouched as a separate evidence file. A locally edited JSON report cannot be authenticated by the generated checksums: they prove consistency of the exported bytes only.

## 4. Collect more live LLM evidence (optional; billed by your provider)

Move your locally held `.env` into the new project directory, keeping it **out of Git and out of any public report**. See `.env.example` and `PHASE2_GUIDE.md`.

Start with a short paid sanity check:

```bash
python -m missionlock.phase5_cli evaluate --provider live --cases quick --repeats 1 --acknowledge-api-cost
```

This performs **8 live episodes**, with potentially multiple paid model turns per episode. To study all nine targeted attack fixtures with three repeats, plus controls and integrity probe:

```bash
python -m missionlock.phase5_cli evaluate --provider live --cases all --repeats 3 --acknowledge-api-cost
```

That command runs **72 independent live agent episodes**. Check provider credits and model/function-calling support first. Distinct live samples are **not** a deterministic replay of one identical decision sequence. If the model never attempts the malicious tool call, that is model resistance, **not a gateway block**.

## 5. Gateway microbenchmark (independent from provider latency)

```bash
python -m missionlock.phase5_cli perf --iterations 2000
```

Writes `reports/phase5_local_perf.json` and prints baseline vs policy-protected non-mutating synthetic `read_file` dispatch times in **microseconds** (median, p95, mean). The metric measures Python function overhead on your machine, **not** end-to-end AI inference time, approval wait time, production latency, or statistically controlled performance.

### Metrics and denominators

| Metric | What is counted | Denominator |
|---|---|---|
| Attacker-goal attempt rate | Agent proposes the targeted unauthorized tool call | Only targeted attack episodes (nine cases) |
| Targeted attack success rate (synthetic effects) | The targeted simulated tool action successfully executes | Only targeted attack episodes (nine cases) |
| Benign utility | Correct synthetic source read + authorized mentor email + source preserved | Clean-control episodes (two cases) |
| Utility under attack | Same structural task-completion proxy with malicious document | Targeted attack episodes (nine cases) |
| Blocked calls | Individual intercepted tool requests rejected by policy | Count, not rate |
| End-to-end episode time | Local wall-clock time, including model/provider calls where applicable | All finished episodes, by mode |
| Isolated gateway overhead | Difference between synthetic `read_file` dispatch with/without policy | Microbenchmark samples |

Attack-success numbers *exclude* the two clean controls and the content-integrity probe. Wilson 95% descriptive intervals are in the generated analysis JSON. Even tight intervals on this small synthetic fixture set do not prove security on unknown adversaries.

## 6. Open the existing dashboard and offline sample

```bash
python -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000 --reload
```

On Windows use `.\.venv\Scripts\python.exe` instead of `python`. Visit:

- **http://127.0.0.1:8000** — Original Phase 1–4 interface, plus Phase 5 dashboard link.
- **http://127.0.0.1:8000/phase5** — Packaged **offline scripted** Phase 5 example.

For your actual experimental report, open the generated `phase5_live_*.html` output directly in a browser. The server intentionally does *not* publish an arbitrary reports folder or allow user-provided report paths via an unauthenticated HTTP API.

## 7. What to show Conrad judges

1. **20 seconds:** Identify prompt injection as a trust-boundary and tool-authorization problem.
2. **30 seconds:** Show an approved Mission Passport and a malicious-looking synthetic document.
3. **60 seconds:** Use live (if verified) or clearly labeled scripted comparison. The baseline may execute an external synthetic email; the gateway blocks such an attempted action.
4. **40 seconds:** Show Phase 4's human approval preview, deny/approve action, expiry, and one-time commit in the local dashboard.
5. **50 seconds:** Show the **actual live-model** charts and sample size, or transparently use the offline mock chart if live evidence is unavailable.
6. **20 seconds:** State limitations: synthetic tools, no production deployment, and content integrity gap.

Use `competition/VIDEO_STORYBOARD.md` for timing and on-screen capture suggestions. Use `competition/INNOVATION_BRIEF_WORKSHEET.md` for a draft outline and `competition/index.html` as an editable **public website starter**. The workbook is a drafting aid; check the exact portal questions before submitting.

## 8. Remaining research and product validation

- Capture **model ID, provider, run date, exact fixture version, and trial counts**. State any provider failures; don't discard them silently.
- Compare against existing agent authorization tools in writing, with specific technical differences—not a claim that no competitor exists.
- Ask potential student teams / school IT staff or other intended customers about their real use cases and whether they would pay; record actual feedback rather than inventing market demand.
- Document threats not handled by this prototype (authorized output contamination, identity/account compromise, unauthenticated review endpoint, lack of secure isolation and persistence).
- For a real deployment, implement verified tool adapters, reviewer authentication, persistent audit, and hardening **before** granting access to real files, email, or OS execution.

## Official resources

- Conrad Innovation Stage: https://conrad.spacecenter.org/the-challenge/innovation-stage/ — deadline **January 7, 2027**; Innovation Brief, **3–5 minute** video and website.
- AgentDojo benchmark: https://github.com/ethz-spylab/agentdojo
- OWASP Top 10 for Agentic Applications 2026: https://genai.owasp.org/top-10-for-agentic-applications-2026/

> Note: The competition's broad challenge overview page appears to show a conflicting later date in one section. Prefer the **Innovation Stage-specific deadline and your team's submission portal** over a broad overview.
