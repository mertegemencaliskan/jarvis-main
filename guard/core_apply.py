#!/usr/bin/env python3
"""Transactional core-apply with rollback.

Stages a patch under a staging dir, verifies it, then applies with a
backup. On any failure the previous state is restored and READY is
retained for review. Dry-run by default; pass --apply to write.
"""
from __future__ import annotations

import argparse, hashlib, json, shutil, sys
from pathlib import Path

def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def apply(staging: Path, target: Path, *, apply_changes: bool) -> dict:
    import os, tempfile
    root = staging / "files"
    ready = staging / "READY"
    if not ready.is_file() or not target.is_dir() or not root.is_dir():
        return {"status": "rejected", "reason": "missing READY, files or target"}
    manifest = json.loads((staging / "request.json").read_text())
    entries = list(root.rglob("*"))
    if root.is_symlink() or any(p.is_symlink() for p in entries):
        return {"status": "rejected", "reason": "linked source"}
    paths = sorted(p.relative_to(root) for p in entries if p.is_file())
    expected = manifest.get("sha256")
    if not paths or expected != {str(p): _hash(root / p) for p in paths}:
        return {"status": "rejected", "reason": "digest mismatch"}
    for p in paths:
        dest = target / p
        if (dest.is_symlink() or dest.resolve() != target.resolve() / p
                or not dest.parent.is_dir() or (dest.exists() and not dest.is_file())):
            return {"status": "rejected", "reason": "unsafe destination"}
    if not apply_changes:
        return {"status": "dry_run", "files": list(expected)}
    with tempfile.TemporaryDirectory(dir=target) as td:
        journal = []
        try:
            for i, p in enumerate(paths):
                dest = target / p
                tmp = Path(td) / "candidate"
                shutil.copy2(root / p, tmp)
                if _hash(tmp) != expected[str(p)]:
                    raise ValueError("source changed")
                backup = Path(td) / str(i) if dest.exists() else None
                if backup:
                    shutil.copy2(dest, backup)
                os.replace(tmp, dest)
                journal.append((dest, backup))
                if _hash(dest) != expected[str(p)]:
                    raise ValueError("verification failed")
            ready.unlink()
        except Exception:
            for dest, backup in reversed(journal):
                if backup:
                    os.replace(backup, dest)
                else:
                    dest.unlink()
            return {"status": "rolled_back"}
    return {"status": "applied", "files": list(expected)}

def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("staging", type=Path); p.add_argument("target", type=Path)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args(argv)
    result = apply(args.staging, args.target, apply_changes=args.apply)
    print(json.dumps(result, indent=2))
    return int(result["status"] not in ("applied", "dry_run"))

if __name__ == "__main__":
    raise SystemExit(main())
