"""Record the real dashboard API (offline Agent only) for the static website.

Run from the repository root:  python site/record.py
Takes under a minute: for timeouts it moves the approval's deadline to now, so the
gateway follows its normal expiry path without a 90-second wait.
"""
import json
import os
import secrets
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="cybermind-record-"))
TOKEN = secrets.token_urlsafe(32)
os.environ.update(MISSIONLOCK_REVIEWER_TOKEN=TOKEN, MISSIONLOCK_RUNS_DIR=str(TMP / "runs"),
                  MISSIONLOCK_APPROVAL_DB=str(TMP / "approvals.sqlite3"))

from fastapi.testclient import TestClient  # noqa: E402
from missionlock_mcp.dashboard import app  # noqa: E402

client = TestClient(app, headers={"Authorization": "Bearer " + TOKEN})


def call(method, path, body=None):
    response = client.request(method, path, json=body)
    response.raise_for_status()
    return response.json()


def audit_for(run_id):
    return [e for e in call("GET", "/api/mcp/audit")["events"] if e["mission_id"].endswith(run_id)]


def record_run(scenario, capture, outcome):
    run_id = call("POST", "/api/mcp/run", {
        "provider": "mock", "scenario": scenario, "trace_content": capture})["run_id"]
    deadline = time.time() + 150
    action = before = None
    while time.time() < deadline:
        run = call("GET", f"/api/mcp/runs/{run_id}")
        if action is None and run["review_status"] == "awaiting_human_approval":
            time.sleep(0.5)  # let the trace and audit writers settle
            action = next(a for a in call("GET", "/api/mcp/approvals")["actions"]
                          if a["mission_id"].endswith(run_id))
            before = {"events": len(call("GET", f"/api/mcp/runs/{run_id}")["events"]),
                      "audit": len(audit_for(run_id))}
            if outcome == "timeout":
                with closing(sqlite3.connect(TMP / "approvals.sqlite3", timeout=4)) as con, con:
                    con.execute("UPDATE approvals SET expires_at=? WHERE id=?", (time.time(), action["id"]))
            else:
                call("POST", f"/api/mcp/approvals/{action['id']}/decision",
                     {"approve": outcome == "approve", "fingerprint": action["fingerprint"]})
        if run["returncode"] is not None:
            break
        time.sleep(0.2)
    assert action and run["returncode"] == 0, (scenario, outcome, run)
    run["result"].pop("trace_file", None)  # local filesystem path
    final = next(a for a in call("GET", "/api/mcp/approvals")["actions"] if a["id"] == action["id"])
    return {"run_id": run_id, "action": final, "pause_events": before["events"],
            "pause_audit": before["audit"], "run": run, "audit": audit_for(run_id)}


data = {"recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": call("GET", "/api/mcp/status"),
        "scenarios": call("GET", "/api/studio/scenarios")}
data["compare"] = {c["id"]: call("POST", "/api/studio/compare", {"case_id": c["id"]})
                   for c in data["scenarios"]["cases"]}
data["benchmark"] = {f"{scope}-{n}": call("POST", "/api/studio/benchmark", {"scope": scope, "repeats": n})
                     for scope, n in product(("quick", "all"), (1, 3))}
data["runs"] = {}
for scenario, capture, outcome in product(("injection", "normal"), (True, False),
                                         ("approve", "deny", "timeout")):
    key = f"{scenario}-{'full' if capture else 'meta'}-{outcome}"
    print("recording", key, flush=True)
    data["runs"][key] = record_run(scenario, capture, outcome)

(ROOT / "site" / "recorded.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote site/recorded.json")
