#!/usr/bin/env python3
"""Offline RSI issue ledger + eval scorecard. JSON-lines, no network."""
from __future__ import annotations

import argparse, json
from pathlib import Path

def append_ledger(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")

def read_ledger(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def scorecard(records: list[dict]) -> dict:
    total = len(records)
    fixed = sum(1 for r in records if r.get("status") == "fixed")
    return {"total": total, "fixed": fixed,
            "fix_rate": round(fixed / total, 4) if total else 0.0}

def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ledger", default="logs/issues.jsonl")
    sub = p.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add"); add.add_argument("--title", required=True); add.add_argument("--status", default="open")
    sub.add_parser("scorecard")
    args = p.parse_args(argv)
    path = Path(args.ledger)
    if args.cmd == "add":
        append_ledger(path, {"title": args.title, "status": args.status})
    else:
        print(json.dumps(scorecard(read_ledger(path)), indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
