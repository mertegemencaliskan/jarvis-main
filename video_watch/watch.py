"""Zoom/watch helper: millisecond frame mapping, crop extraction, CLI.

Local files only. ``python3 -m video_watch.watch`` extracts a still frame
at a timestamp, optionally cropped/zoomed, via ffmpeg.

Examples::

    python3 -m video_watch.watch input.mp4 --at 1500 --out frame.png
    python3 -m video_watch.watch input.mp4 --at 1500 --crop 320x240+160+120 --out zoom.png
    python3 -m video_watch.watch input.mp4 --at 1500 --zoom 2 --out zoom.png
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .audio_forensics import require_local_file, require_ffmpeg, png_destination

_CROP_RE = re.compile(r"^(\d+)x(\d+)\+(\d+)\+(\d+)$")


def frame_at(timestamp_ms: int, fps: float) -> int:
    if fps <= 0:
        raise ValueError("fps must be positive")
    return int(round(timestamp_ms / 1000 * fps))


def zoom_window(center_ms: int, radius_ms: int = 2000) -> dict:
    if radius_ms < 0:
        raise ValueError("radius_ms must be >= 0")
    return {"start_ms": max(0, center_ms - radius_ms), "end_ms": center_ms + radius_ms, "center_ms": center_ms}


def parse_crop(spec: str) -> tuple[int, int, int, int]:
    """Parse ffmpeg-style ``WxH+X+Y`` crop spec into (w, h, x, y)."""
    m = _CROP_RE.match(spec.strip())
    if not m:
        raise ValueError(f"invalid crop spec (want WxH+X+Y): {spec!r}")
    w, h, x, y = (int(g) for g in m.groups())
    if w <= 0 or h <= 0:
        raise ValueError("crop width/height must be positive")
    return w, h, x, y


def extract_frame(
    path: str | Path,
    out: str | Path,
    *,
    at_ms: int,
    crop: str | None = None,
    zoom: float | None = None,
    fps: float = 30.0,
) -> dict:
    """Extract one frame at ``at_ms`` to ``out`` (local files only).

    ``crop`` (``WxH+X+Y``) takes precedence over ``zoom`` (integer/float
    scale of the centre region). Returns a JSON-serialisable summary.
    """
    if at_ms < 0:
        raise ValueError("at_ms must be >= 0")
    if zoom is not None and zoom <= 0:
        raise ValueError("zoom must be positive")
    src = require_local_file(path)
    exe = require_ffmpeg()
    filters: list[str] = []
    if crop:
        w, h, x, y = parse_crop(crop)
        filters.append(f"crop={w}:{h}:{x}:{y}")
    elif zoom:
        filters.append(f"crop=w='iw/{zoom:.3f}':h='ih/{zoom:.3f}':x='(iw-ow)/2':y='(ih-oh)/2'")
    cmd = [
        exe, "-v", "error", "-ss", f"{at_ms / 1000:.3f}", "-protocol_whitelist", "file", "-i", str(src),
    ]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    cmd += ["-frames:v", "1", "-update", "1", "-n", str(png_destination(out))]
    subprocess.run(cmd, capture_output=True, timeout=120, check=True)
    dest = Path(out)
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError(f"frame output not produced: {dest}")
    return {
        "status": "ok",
        "source": str(src),
        "output": str(dest),
        "at_ms": at_ms,
        "frame": frame_at(at_ms, fps),
        "fps": fps,
        "crop": crop,
        "zoom": zoom,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Extract a frame (optionally cropped/zoomed) from a local video.")
    p.add_argument("input", help="local video file (no URLs)")
    p.add_argument("--at", type=int, required=True, help="timestamp in milliseconds")
    p.add_argument("--out", required=True, help="output image path (e.g. frame.png)")
    p.add_argument("--crop", help="crop as WxH+X+Y, e.g. 320x240+160+120")
    p.add_argument("--zoom", type=float, help="centre zoom factor, e.g. 2")
    p.add_argument("--fps", type=float, default=30.0, help="fps used for the reported frame number")
    args = p.parse_args(argv)
    try:
        result = extract_frame(
            args.input, args.out, at_ms=args.at,
            crop=args.crop, zoom=args.zoom, fps=args.fps,
        )
    except (ValueError, FileNotFoundError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
