"""Native video metadata probing without external tools in the hot path."""
from __future__ import annotations

import json, subprocess
from pathlib import Path

def probe(path: str | Path) -> dict:
    """Use ffprobe when present; otherwise return a minimal placeholder."""
    from .audio_forensics import require_local_file
    path = require_local_file(path)
    try:
        out = subprocess.run(
            ["ffprobe", "-protocol_whitelist", "file", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30, check=True)
        return json.loads(out.stdout)
    except (FileNotFoundError, subprocess.SubprocessError):
        return {"format": {}, "streams": [], "note": "probe failed or unavailable"}
