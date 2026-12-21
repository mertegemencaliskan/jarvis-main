#!/usr/bin/env python3
"""Offline RSI eval: JSONL expected vs actual → scorecard.

Each line of an eval file looks like::

    {"id": "case-1", "expected": "fixed", "actual": "fixed", "title": "..."}

``expected``/``actual`` are free-form status strings; a case passes when
they match exactly. No network, no LLM — pure stdlib scoring.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_eval(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"eval file not found: {p}")
    records: list[dict] = []
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{p}:{lineno}: invalid JSON: {exc}") from exc
    return records


def scorecard(records: list[dict]) -> dict:
    """Aggregate expected-vs-actual into a scorecard."""
    total = len(records)
    passed = sum(1 for r in records if isinstance(r.get("expected"), str) and r.get("expected") == r.get("actual"))
    confusion: dict[str, dict[str, int]] = {}
    missing: list[str] = []
    for r in records:
        exp, act = r.get("expected"), r.get("actual")
        if not isinstance(exp, str) or not isinstance(act, str):
            missing.append(str(r.get("id", "<no-id>")))
            continue
        confusion.setdefault(exp, {})
        confusion[exp][act] = confusion[exp].get(act, 0) + 1
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "confusion": confusion,
        "malformed": missing,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Offline expected-vs-actual eval scorecard (JSONL).")
    p.add_argument("file", help="JSONL eval file with {id, expected, actual}")
    args = p.parse_args(argv)
    try:
        card = scorecard(read_eval(args.file))
    except (FileNotFoundError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    print(json.dumps(card, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
