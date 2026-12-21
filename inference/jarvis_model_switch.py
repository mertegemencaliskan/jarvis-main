#!/usr/bin/env python3
"""Atomic dual-model switch: write a new profile, fsync, then rename
the pointer file into place so readers never see a half-written state."""
from __future__ import annotations

import argparse, json, os
from pathlib import Path

def switch(profile: str, profiles: dict, state_path: Path) -> dict:
    if profile not in profiles:
        return {"status": "rejected", "reason": f"unknown profile: {profile}"}
    state_path.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=state_path.parent, delete=False) as fh:
        tmp = Path(fh.name)
        try:
            json.dump({"active": profile, "profile": profiles[profile]}, fh)
            fh.flush()
            os.fsync(fh.fileno())
            os.replace(tmp, state_path)
        finally:
            tmp.unlink(missing_ok=True)
    return {"status": "switched", "active": profile}

def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("profile"); p.add_argument("--config", required=True)
    p.add_argument("--state", default="state/splash_model_profile.json")
    args = p.parse_args(argv)
    cfg = json.loads(Path(args.config).read_text())
    print(json.dumps(switch(args.profile, cfg.get("profiles", {}), Path(args.state)), indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
