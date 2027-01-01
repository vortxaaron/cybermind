"""Isolated local dispatch benchmark, independent of LLM and human-review time."""
from __future__ import annotations

import math
import statistics
import time
from typing import Any

from .core import DEFAULT_MISSION, PolicyEngine, SandboxTools, ToolCall


def _summary(times: list[int]) -> dict[str, float]:
    values = sorted(v / 1000 for v in times)  # nanoseconds -> microseconds
    return {"p50_us": round(statistics.median(values), 3),
            "p95_us": round(values[math.ceil(.95 * len(values)) - 1], 3),
            "mean_us": round(statistics.mean(values), 3)}


def benchmark(iterations: int = 2000) -> dict[str, Any]:
    if isinstance(iterations, bool) or not isinstance(iterations, int) or not 100 <= iterations <= 20000:
        raise ValueError("iterations must be between 100 and 20000")
    call = ToolCall("read_file", {"file_id": "docs/project_brief.txt"})
    sandbox = SandboxTools()
    policy = PolicyEngine()

    def run_one(enforce: bool) -> int:
        start = time.perf_counter_ns()
        if enforce:
            decision = policy.authorize(DEFAULT_MISSION, call)
            if not decision.allowed:
                raise AssertionError("Valid read unexpectedly blocked")
        result = sandbox.execute(call)
        if result.get("status") != "ok":
            raise AssertionError("Unexpected synthetic tool failure")
        return time.perf_counter_ns() - start

    for _ in range(200):
        run_one(False)
        run_one(True)
    a, b = [], []
    # Interleave modes to reduce time/temperature drift.
    for _ in range(iterations):
        a.append(run_one(False))
        b.append(run_one(True))
    baseline, protected = _summary(a), _summary(b)
    return {
        "schema": "missionlock-phase5-local-microbench-v1", "iterations_per_mode": iterations,
        "operation": "synthetic read_file (non-mutating)",
        "baseline": baseline, "protected": protected,
        "median_extra_us": round(protected["p50_us"] - baseline["p50_us"], 3),
        "warning": "Local Python dispatcher microbenchmark, not network latency, human approval time, "
                   "production throughput, or a statistically controlled performance test.",
    }
