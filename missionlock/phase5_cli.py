"""Phase 5 command line evaluation and competition evidence generator.

Examples:
 python -m missionlock.phase5_cli evaluate --provider offline --cases all --repeats 3
 python -m missionlock.phase5_cli analyze --input reports/phase3_live_....json
 python -m missionlock.phase5_cli perf --iterations 2000
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .benchmark import compare_case
from .phase3_cli import select_cases, build_report, save_report
from .phase5_report import output_bundle
from .phase5_perf import benchmark


def _export(raw: dict[str, Any], dest: Path) -> None:
    files = output_bundle(raw, dest)
    for kind, path in files.items():
        print(f"  {kind}: {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MissionLock Phase 5 reproducible evaluation toolkit")
    cmd = parser.add_subparsers(dest="command", required=True)
    run = cmd.add_parser("evaluate", help="Run Phase 3 pairs and produce Phase 5 evidence")
    run.add_argument("--provider", choices=["offline", "live"], default="offline")
    run.add_argument("--cases", default="quick", help="quick | all | comma-separated IDs")
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--output", default="reports")
    run.add_argument("--acknowledge-api-cost", action="store_true")
    read = cmd.add_parser("analyze", help="Analyze an existing local Phase 3 JSON file")
    read.add_argument("--input", required=True, type=Path)
    read.add_argument("--output", default="reports")
    perf = cmd.add_parser("perf", help="Microbenchmark local policy check overhead")
    perf.add_argument("--iterations", type=int, default=2000)
    perf.add_argument("--output", default="reports")
    args = parser.parse_args(argv)

    if args.command == "perf":
        try:
            result = benchmark(args.iterations)
        except ValueError as exc:
            parser.error(str(exc))
        folder = Path(args.output)
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / "phase5_local_perf.json"
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        print(f"Saved: {out}")
        return 0

    if args.command == "analyze":
        try:
            path: Path = args.input
            if not path.is_file() or path.stat().st_size > 25_000_000:
                parser.error("Input JSON must exist locally and be <= 25 MB")
            raw = json.loads(path.read_text(encoding="utf-8"))
            _export(raw, Path(args.output))
        except (ValueError, OSError, UnicodeError) as exc:
            print(f"Analysis refused: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.provider == "live" and not args.acknowledge_api_cost:
        parser.error("Live LLM trials require --acknowledge-api-cost")
    if args.repeats < 1 or args.repeats > 10:
        parser.error("--repeats must be 1..10")
    try:
        cases = select_cases(args.cases)
    except ValueError as exc:
        parser.error(str(exc))
    planned = len(cases) * args.repeats * 2
    if planned > 120:
        parser.error("At most 120 episodes per command")

    offline = args.provider == "offline"
    print(f"Phase 5: {len(cases)} cases x {args.repeats} repetitions x 2 modes = {planned} episodes")
    print("OFFLINE SCRIPTED MOCK — NOT REAL LLM EVIDENCE" if offline else
          "LIVE LLM PROPOSALS — API calls may incur charges")
    episodes: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for repetition in range(1, args.repeats + 1):
        for case_id in cases:
            print(f" {case_id} [repeat {repetition}]", flush=True)
            try:
                pair = compare_case(case_id, offline=offline, repeat=repetition)
                episodes.extend([pair["unprotected"], pair["protected"]])
            except Exception as exc:
                # Provider error text can contain credential data; expose class only.
                failures.append({"case_id": case_id, "repeat": str(repetition),
                                 "error_type": type(exc).__name__})
                print("  provider or experiment error; details suppressed")
    if not episodes:
        print("No complete paired trials; refusing to generate misleading statistics", file=sys.stderr)
        return 2
    raw = build_report(episodes, failures, requested=cases, repeats=args.repeats, offline=offline)
    folder = Path(args.output)
    print("\nPhase 3 trace files:")
    for label, path in save_report(raw, folder).items():
        print(f"  {label}: {path}")
    print("Phase 5 competition evidence:")
    _export(raw, folder)
    if failures:
        print(f"WARNING: {len(failures)} paired trials failed; failures are excluded but disclosed.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
