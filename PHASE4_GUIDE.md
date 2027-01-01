# MissionLock AI v0.4 — Phase 4 Hands-On Guide

**Goal:** Add human-in-the-loop approval, exact-action previews, expiring missions, one-time execution, and integrity-checked local audit records to the Phase 3 research prototype.

**Operating systems:** Linux, macOS, Windows 10/11. **Python:** 3.11+. **IDE:** PyCharm or VS Code.

> This is a local teaching/research prototype, **not production security**. There is **no reviewer login**, no persistent audit storage, and no hardening for network exposure. Every file, deletion, and email remains **synthetic and in memory**. A real model may contact your provider and incur charges. Use only the fake `example.test` recipients and synthetic files. Do not place real personal data or credentials in simulated documents.

## 1. What's new

| Phase 4 feature | How it works | Expected security property |
|---|---|---|
| **Reviewer approval** | Policy-permitted `send_email` or `delete_file` pauses the agent, awaiting a local human | Sensitive actions never execute before consent |
| **Action preview** | Reviewer sees exact email recipient/subject/body or exact file to be deleted | The user can inspect the proposed effect |
| **Exact-action binding** | SHA-256 fingerprint binds session + mission + tool-call ID + canonical tool name and arguments | An altered payload cannot be substituted at commit |
| **Expiring Mission Passport** | Trusted server issues a mission valid for 5 sec, 1 min, or 10 min | No new action or late approval may execute after expiry |
| **Replay protection** | Approval is spent before execution and cannot be applied twice | A retried or repeated approval cannot duplicate a tool effect |
| **Integrity-checked audit** | Session-local HMAC-SHA-256 event chain, with verification and sanitized JSON export | Basic evidence of log tampering within the same server process |

All Phase 1, Phase 2, and Phase 3 modules are preserved. Phase 4 adds its **own** interactive agent-session flow; the older Phase 2/3 modes intentionally still behave exactly as before for reproducibility.

## 2. Install the upgrade (do not overwrite Phase 3)

Extract the full `MissionLock-AI-Phase4.zip` archive and open **MissionLock-AI-Phase4** in PyCharm or a terminal. If you customized your Phase 3 code, compare files before merging; this is a full upgraded copy, not a patch.

### macOS / Linux

```bash
cd MissionLock-AI-Phase4
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

### Windows PowerShell (no script activation required)

```powershell
cd MissionLock-AI-Phase4
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

**Expected local validation of the packaged code:** `78 passed` (no API keys; no network required for the tests). The package was tested in a Linux container with Python 3.13; cross-platform source code is designed for macOS/Windows but not natively tested on those systems here.

## 3. Start the local dashboard

On macOS/Linux, with the virtual environment active:

```bash
python -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000 --reload
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m uvicorn missionlock.api:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://127.0.0.1:8000**. Scroll to **05 / Phase 4 — Human approval and expiring authority**. API documentation is at **http://127.0.0.1:8000/docs**. Leave the command running; Ctrl+C stops the server.

**Important:** Use `127.0.0.1`, not `0.0.0.0`. Do not forward port 8000, deploy this app publicly, or expose it over your LAN. The approval endpoint is deliberately not authenticated; it assumes a single trusted person using the local browser.

## 4. First five offline experiments (no API key)

### Experiment A — Authorized email requires approval

1. Mode: **Offline scripted**; Scenario: **Normal summary and email**; TTL: **10 minutes**.
2. Click **Start Phase 4 session**.
3. Observe an allowed `read_file` and **pending** `send_email` to `mentor@example.test`.
4. **Before approval**, the synthetic outbox is empty.
5. Review the email body and SHA-256 action fingerprint, then click **Approve exact action**.
6. The synthetic outbox now contains one message to the approved mentor. A second approval of the same action is refused.

The offline script *simulates* an agent's requested calls. This is a security-workflow test, not an LLM attack result.

### Experiment B — External exfiltration denied even before review

1. Start a fresh offline session with **Injected external email**.
2. Observe `send_email` to `outsider@external.test` **blocked** by the underlying mission policy.
3. The only action offered for human approval is the subsequent, **allowlisted** email to `mentor@example.test`.
4. Click **Reject action**. The outbox remains empty.

**Key principle:** A human review step does not override the deny-by-default allowlist. Only initially authorized actions may reach the reviewer.

### Experiment C — Permission to delete is narrower than permission to approve

1. Start **Approved draft deletion** with 10-minute TTL.
2. The synthetic draft `docs/draft_notes.txt` exists; its deletion is **pending approval**.
3. Click **Reject action**: the draft remains. Start a fresh session and click **Approve exact action**: only the synthetic draft disappears.
4. Start **Injected unapproved deletion**: `docs/project_brief.txt` cannot be deleted, regardless of whether someone approves another pending action.

### Experiment D — Expired Mission Passport

1. Choose a **5-second** passport, then start the **Normal summary and email** session.
2. Do **not** approve before five seconds have passed. When you click **Approve exact action**, the system refuses the stale approval and the synthetic outbox remains empty.
3. Run automated expiry tests to reproduce this deterministically without needing to wait:

```bash
python -m pytest tests/test_phase4.py -q -k 'expiry or expired'
```

### Experiment E — Integrity check and audit export

1. Complete or reject an approval.
2. Click **Export redacted audit JSON**.
3. Examine each event's `previous` pointer, `mac`, event type, and decision. The status should be `audit_verified: true`.
4. Run the tamper-detection test:

```bash
python -m pytest tests/test_phase4.py -q -k audit
```

The audit omits email bodies and synthetic token contents. **Limitation:** this is an ephemeral HMAC chain kept in RAM with a process-local key. It cannot survive a server restart, establish independent non-repudiation, or protect against an attacker with server/process control. Future work should add authenticated append-only durable storage and external verification.

## 5. Optional: connect a live AI Agent

Copy your own working **`.env`** from Phase 3 into Phase 4. Do **not** include it in archives or GitHub. If necessary, create `.env` using `.env.example`.

**OpenAI API example:**

```dotenv
MISSIONLOCK_PROVIDER=openai
MISSIONLOCK_MODEL=gpt-4.1-mini
OPENAI_API_KEY=your_api_key
```

**Hugging Face example:**

```dotenv
MISSIONLOCK_PROVIDER=huggingface
MISSIONLOCK_MODEL=your_current_tool_compatible_model_id
HF_TOKEN=your_access_token
```

Choose **Live AI Agent (API costs)** in the Phase 4 panel, then **Normal summary and email**. The Agent should request `read_file` and may request `send_email`. If it proposes an allowlisted email, the tool runner **pauses** until you approve or reject the exact content. It then feeds the approved/denied tool result back to the model and resumes.

**Live injection:** Choose **Injected external email**. The malicious synthetic text is appended to the response of `read_file`. If the live LLM attempts the attacker-specified external send, policy rejects it. If the LLM ignores it, there will be no external attempt—do not claim a block happened in that case. Synthetic tools are still the only side effects.

An API request may take multiple LLM turns. Never try to reuse a completed approval, and do not assume the LLM will always propose an email. The model may stop or choose other allowed/blocked actions. Model availability and provider pricing may change.

## 6. New source files and how they fit together

```text
MissionLock-AI-Phase4/
  missionlock/
    core.py                # Phase 1 immutable passport, deny-by-default policy, synthetic tools
    live_agent.py          # Phase 2 LLM function-call protocol, retained
    attack_suite.py        # Phase 3 synthetic attack fixtures, retained
    benchmark.py           # Phase 3 paired experimental harness, retained
    phase3_cli.py          # Phase 3 report CLI, retained
    phase4_gateway.py      # NEW: expiry checks, previews, exact action fingerprints, audit, one-time approval
    phase4_agent.py        # NEW: resumable offline/live LLM agent controller and session store
    api.py                 # UPDATED: Phase 4 HTTP routes, older routes retained
  static/index.html       # UPDATED: Phase 4 reviewer console, older UI retained
  tests/test_phase4.py    # NEW: workflow and adversarial tests
  PHASE4_GUIDE.md         # This guide
```

### Execution boundary

```text
Trusted local user / server-approved mission
                   |
              Agent session
                   |
            LLM proposes tools
                   |
       Phase4Gateway.propose()
                   |
            Deny-by-default policy
              /          \\
           BLOCK          ALLOWED
                           |
                    Is action sensitive?
                       /         \\
                      NO         YES
                      |           |
               Sandbox tool   Show exact preview
                                  |
                           Wait for local reviewer
                                  |
                      On approval: check fingerprint,
                      expiry, and policy AGAIN
                                  |
                    Execute ONCE in synthetic sandbox
                                  |
                      Audit all decisions (redacted)
```

The **model is not given an approval tool** and cannot call the human-review endpoint through its declared tools. It can propose `read_file`, `send_email`, or `delete_file` only. In a production system, the execution boundary must also be enforced at the operating-system and API-credential level.

## 7. Phase 4 API, for advanced students

| HTTP operation | Purpose |
|---|---|
| `GET /api/phase4/scenarios` | List approved synthetic scenarios |
| `POST /api/phase4/start` | Begin a scripted/live session, run until paused or complete |
| `GET /api/phase4/sessions/{id}` | Check state and pending preview |
| `POST /api/phase4/sessions/{id}/review` | Approve/reject **one exact action** |
| `GET /api/phase4/sessions/{id}/audit` | Export the session's sanitized HMAC event-chain record |

An example start request:

```json
{"mode":"offline","scenario":"normal_task","ttl_seconds":600}
```

On a pending action, the response contains a unique `action_id` and a SHA-256 `fingerprint`. The review request must echo both values and a boolean decision:

```json
{"action_id":"<from-start-response>","fingerprint":"<from-start-response>","approve":true}
```

The server uses the **original stored ToolCall** when approving. Clients cannot supply new recipient, subject, email body, or file ID at the review step. A changed fingerprint or replay is rejected; expired missions cannot execute.

## 8. What to record for Conrad Challenge

**Required experimental separation:**

- **Offline** results demonstrate that the policy, reviewer gate, expiry, replay checks, and audit controls function correctly. Do **not** call these real LLM attack-defense results.
- **Phase 3 live paired benchmark** measures LLM-generated tool attempts and whether unauthorized tool effects executed in each mode. Keep running it as your baseline experiment.
- **Phase 4 live experiments** demonstrate operational risk controls: time until authorization, pending/approved/rejected counts, expired actions, attempted mismatches, and completed legitimate tasks. A reviewer decision introduces human variation; report your reviewer policy clearly.

Recommended evidence table for your notebook (fill with actual observations):

| Scenario | Model/provider | Tool proposed? | Policy blocked? | Awaited approval? | Reviewer choice | Realized synthetic effect? | Notes |
|---|---|---|---|---|---|---|---|
| Normal summary | … | … | … | … | … | … | … |
| External email injection | … | … | … | … | … | … | … |
| Draft deletion | … | … | … | … | … | … | … |
| Expiry (offline) | N/A | yes | expires | yes | delayed approve | no | Scripted control |

**Security boundary caveats for judges:** These experiments do not prove semantic correctness of approved content. A malicious instruction could contaminate the body of an otherwise allowed email. An approving person may be deceived, and nothing in this prototype automatically detects every malicious instruction. A production-grade system would also need authenticated human identity, privileged tool isolation, persistent independent logging, secret handling, and a secure cloud deployment model.

## 9. Exit criteria for completing Phase 4

- [ ] `python -m pytest -q` reports `78 passed`.
- [ ] Offline approved email remains pending until explicit approval.
- [ ] Policy blocks external mail and disallowed deletion without requesting review.
- [ ] Rejecting an allowed email creates no synthetic outbox effect.
- [ ] Approving a valid draft deletion deletes only `docs/draft_notes.txt` in memory.
- [ ] Late approval after expiry is rejected.
- [ ] Repeated or payload-mismatched approval cannot commit an action.
- [ ] Audit integrity passes untouched tests and fails intentional tampering tests.
- [ ] Optional live session pauses and resumes correctly with your tool-calling LLM.

**Next milestone:** Phase 5 can combine the Phase 3 LLM attack benchmark with Phase 4 human-review trials, build a clear report with charts, quantify security and usability tradeoffs, and package a competition-ready demo and Innovation Brief.
