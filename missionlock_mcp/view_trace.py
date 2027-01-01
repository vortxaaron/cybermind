"""Inspect local MissionLock agent interaction trace files (JSON Lines)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def render(path: Path, *, event: str | None = None, turn: int | None = None,
           details: bool = False) -> str:
    rows: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for n, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL record on line {n}") from exc
            if event and item.get("event") != event:
                continue
            if turn is not None and item.get("turn") != turn:
                continue
            if details:
                rows.append(json.dumps(item, indent=2, ensure_ascii=False))
                continue
            header = f'{item.get("elapsed_ms", "?"):>10} ms  {item.get("event", "unknown")}'
            if "turn" in item:
                header += f'  turn={item["turn"]}'
            for field in ("tool", "status", "stop_reason"):
                if field in item:
                    header += f'  {field}={str(item[field])[:80]}'
            rows.append(header)
    return "\n".join(rows) if rows else "No matching trace records."


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect local MissionLock JSONL interaction trace")
    parser.add_argument("path", type=Path)
    parser.add_argument("--event", help="Filter by event name (for example llm.request)")
    parser.add_argument("--turn", type=int, help="Filter by LLM turn number")
    parser.add_argument("--details", action="store_true", help="Print full event JSON; may include sensitive content")
    args = parser.parse_args()
    try:
        print(render(args.path, event=args.event, turn=args.turn, details=args.details))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Trace reading error: {exc}\n")


if __name__ == "__main__":
    main()
