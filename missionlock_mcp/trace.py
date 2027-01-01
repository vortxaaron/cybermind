"""Opt-in, local-only JSONL trace for the agent/MCP control flow.

Default mode records timing/decisions, not prompts, file bodies, or email text.
Full-message capture is an explicit opt-in for synthetic, trusted demos only.
No API keys are read or logged by this module.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class InteractionTrace:
    def __init__(self, path: Path | None = None, *, include_content: bool = False, verbose: bool = False):
        if include_content and path is None:
            raise ValueError("--trace-content requires --trace-file")
        self.path = Path(path) if path is not None else None
        self.include_content = include_content
        self.verbose = verbose
        self._fp = None
        self._start = time.perf_counter()
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Private by default on POSIX; Windows inherits user directory ACLs.
            fd = os.open(self.path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
            if os.name == "posix":
                os.fchmod(fd, 0o600)
            self._fp = os.fdopen(fd, "w", encoding="utf-8")

    def emit(self, event: str, *, turn: int | None = None, **data: Any) -> None:
        if self._fp is None and not self.verbose:
            return
        record: dict[str, Any] = {
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_ms": round((time.perf_counter() - self._start) * 1000, 3),
            "event": event,
        }
        if turn is not None:
            record["turn"] = turn
        record.update(data)
        if self._fp is not None:
            self._fp.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._fp.flush()
        if self.verbose:
            # One concise line per event. Do not print raw message contents.
            parts = [f"{record['elapsed_ms']:>9.1f}ms", event]
            if turn is not None:
                parts.append(f"turn={turn}")
            for key in ("tool", "status", "stop_reason", "model"):
                if key in data:
                    parts.append(f"{key}={str(data[key])[:70]}")
            print("[MissionLock TRACE] " + " ".join(parts), file=sys.stderr, flush=True)

    def close(self) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def __enter__(self) -> "InteractionTrace":
        return self

    def __exit__(self, *unused: Any) -> None:
        self.close()
