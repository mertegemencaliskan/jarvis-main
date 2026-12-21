"""LaunchAgent wrapper. Generates a plist and writes it only with
--install; dry-run prints the plist so you can inspect it first."""
from __future__ import annotations

import argparse, json
from pathlib import Path

def plist(program: str, label: str = "com.example.jarvis") -> str:
    import plistlib
    if not Path(program).is_absolute():
        raise ValueError("use an absolute executable path")
    return plistlib.dumps({
        "Label": label, "ProgramArguments": [program], "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
    }).decode()

def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--program", required=True)
    p.add_argument("--install", action="store_true", help="write to ~/Library/LaunchAgents")
    args = p.parse_args(argv)
    content = plist(args.program)
    if args.install:
        dest = Path.home() / "Library/LaunchAgents/com.example.jarvis.plist"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x") as stream:
            stream.write(content)
        print(json.dumps({"status": "installed", "path": str(dest)}))
    else:
        print(content)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
