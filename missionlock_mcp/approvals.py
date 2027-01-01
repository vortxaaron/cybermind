"""v0.6C: cross-process one-time approval ledger (stdlib SQLite).

No model-facing approval capability exists. The trusted reviewer approves an
immutable, fingerprinted proposal. The gateway alone claims and executes it.
Claim-before-execute is intentionally fail-closed: after a crash an ambiguous
'certainly sent?' action is never retried automatically.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DB = Path(__file__).resolve().parent.parent / "mcp_demo_data" / "approvals.sqlite3"


def canonical(name: str, args: dict[str, Any], mission_id: str) -> str:
    return json.dumps({"mission_id": mission_id, "tool": name, "arguments": args},
                      ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def fingerprint(name: str, args: dict[str, Any], mission_id: str, action_id: str) -> str:
    return hashlib.sha256((canonical(name, args, mission_id) + "|" + action_id).encode()).hexdigest()


@dataclass
class ApprovalLedger:
    db: Path = DEFAULT_DB
    clock: Any = time.time

    def __post_init__(self):
        self.db = Path(self.db)
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY, mission_id TEXT NOT NULL,
                tool TEXT NOT NULL, args TEXT NOT NULL, fingerprint TEXT NOT NULL,
                status TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL,
                decided_at REAL, completed_at REAL, result TEXT
            )""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status, created_at)")

    def _open(self):
        con = sqlite3.connect(str(self.db), timeout=4.0, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=4000")
        con.execute("PRAGMA journal_mode=WAL")
        return con

    @staticmethod
    def _row(r):
        if r is None:
            return None
        obj = dict(r)
        obj["arguments"] = json.loads(obj.pop("args"))
        return obj

    def create(self, mission_id: str, name: str, args: dict[str, Any], *,
               ttl: float = 90) -> dict[str, Any]:
        if name not in {"send_email", "delete_file"}:
            raise ValueError("Only sensitive tools can be approved")
        if not 0 < ttl <= 3600:
            raise ValueError("Invalid approval TTL")
        action_id = secrets.token_hex(16)
        now = self.clock()
        fp = fingerprint(name, args, mission_id, action_id)
        with self._open() as con:
            con.execute("""INSERT INTO approvals
                (id, mission_id, tool, args, fingerprint, status, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (action_id, mission_id, name, json.dumps(args, sort_keys=True), fp, now, now + ttl))
        return self.get(action_id)

    def expire_due(self) -> int:
        """Fail-close proposals past expiry, including approvals never claimed."""
        with self._open() as con:
            cur = con.execute("UPDATE approvals SET status='expired' "
                              "WHERE status IN ('pending','approved') AND expires_at <= ?", (self.clock(),))
            return cur.rowcount

    def get(self, action_id: str) -> dict[str, Any] | None:
        self.expire_due()
        with self._open() as con:
            return self._row(con.execute("SELECT * FROM approvals WHERE id=?", (action_id,)).fetchone())

    def list_recent(self, limit: int = 100) -> list[dict[str, Any]]:
        self.expire_due()
        with self._open() as con:
            rows = con.execute("SELECT * FROM approvals ORDER BY created_at DESC LIMIT ?", (min(limit, 200),)).fetchall()
        return [self._row(r) for r in rows]

    def decide(self, action_id: str, approved: bool, fp: str) -> dict[str, Any]:
        with self._open() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM approvals WHERE id=?", (action_id,)).fetchone()
            if row is None or not secrets.compare_digest(str(row["fingerprint"]), fp):
                raise ValueError("Unknown action or fingerprint mismatch")
            if row["status"] != "pending":
                raise ValueError("Action already decided; review cannot be replayed")
            now = self.clock()
            status = "approved" if approved and now < row["expires_at"] else (
                "expired" if now >= row["expires_at"] else "denied")
            con.execute("UPDATE approvals SET status=?, decided_at=? WHERE id=?",
                        (status, now, action_id))
            con.commit()
        return self.get(action_id)

    def claim(self, action_id: str, *, expected_name: str, expected_args: dict,
              expected_mission: str, mission_expired: bool = False) -> bool:
        """Atomic claim; only one caller can transition approved → executing."""
        with self._open() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM approvals WHERE id=?", (action_id,)).fetchone()
            if row is None or row["status"] != "approved":
                con.rollback()
                return False
            matching = (row["tool"] == expected_name and row["mission_id"] == expected_mission and
                        row["args"] == json.dumps(expected_args, sort_keys=True) and
                        secrets.compare_digest(row["fingerprint"], fingerprint(
                            expected_name, expected_args, expected_mission, action_id)))
            if not matching or mission_expired or self.clock() >= row["expires_at"]:
                con.execute("UPDATE approvals SET status='expired' WHERE id=?", (action_id,))
                con.commit()
                return False
            con.execute("UPDATE approvals SET status='executing' WHERE id=?", (action_id,))
            con.commit()
            return True

    def finish(self, action_id: str, result: dict[str, Any] | None, *, uncertain: bool = False):
        """Transitions only from executing. Uncertain backend errors are not retried."""
        with self._open() as con:
            con.execute("BEGIN IMMEDIATE")
            r = con.execute("SELECT status FROM approvals WHERE id=?", (action_id,)).fetchone()
            if r is None or r["status"] != "executing":
                raise ValueError("Action is not executing")
            status = "error_uncertain" if uncertain else "executed"
            # Persist only a brief outcome, not email contents or confidential tool data.
            outcome = {"status": str((result or {}).get("status", "unknown"))[:40]}
            con.execute("UPDATE approvals SET status=?, completed_at=?, result=? WHERE id=?",
                        (status, self.clock(), json.dumps(outcome), action_id))
            con.commit()
        return self.get(action_id)
