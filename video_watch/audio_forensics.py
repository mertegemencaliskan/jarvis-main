"""Audio forensics: real transient-onset detection and spectrograms.

Local files only — no URLs, no network. Audio is decoded with ffmpeg
to raw mono PCM and analysed with an RMS energy-rise onset detector.
Spectrograms are rendered with ffmpeg's ``showspectrumpic`` filter.
"""
from __future__ import annotations

import math
import shutil
import statistics
import struct
import subprocess
from pathlib import Path

_SAMPLE_RATE = 16000  # Hz, mono s16le for analysis


def require_local_file(path: str | Path) -> Path:
    """Return a Path, rejecting URLs and missing files (fail closed)."""
    raw = str(path)
    if "://" in raw or raw.startswith(("file://", "\\\\")):
        raise ValueError(f"local files only: {path!r}")
    p = Path(raw).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"not a local file: {p}")
    return p.resolve()


def png_destination(out):
    raw = str(out)
    dest = Path(out)
    if "://" in raw or dest.suffix.lower() != ".png" or dest.exists() or dest.is_symlink():
        raise ValueError("choose a new local PNG filename")
    return dest.resolve()


def require_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH")
    return exe


def decode_pcm16_mono(path: str | Path, *, sample_rate: int = _SAMPLE_RATE) -> bytes:
    """Decode a local media file to raw mono s16le PCM via ffmpeg."""
    src = require_local_file(path)
    exe = require_ffmpeg()
    cmd = [
        exe, "-v", "error", "-protocol_whitelist", "file", "-i", str(src), "-vn", "-ac", "1",
        "-ar", str(sample_rate), "-f", "s16le", "-acodec", "pcm_s16le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=120, check=True)
    return proc.stdout


def detect_transients(samples: bytes, *, threshold: float = 0.7) -> list[int]:
    """Return sample indices where amplitude jumps above threshold * peak.

    Kept for raw-PCM callers; prefer :func:`transient_onsets_ms` for files.
    """
    n = len(samples) // 2
    if not n:
        return []
    vals = struct.unpack(f"<{n}h", samples[: n * 2])
    peak = max(abs(v) for v in vals) or 1
    return [i for i, v in enumerate(vals) if abs(v) >= threshold * peak]


def _frame_rms(samples: bytes, *, hop: int, sample_rate: int) -> list[float]:
    n = len(samples) // 2
    vals = struct.unpack(f"<{n}h", samples[: n * 2]) if n else ()
    out: list[float] = []
    for start in range(0, n - hop + 1, hop):
        frame = vals[start:start + hop]
        out.append(math.sqrt(sum(v * v for v in frame) / len(frame)) if frame else 0.0)
    return out


def transient_onsets_ms(
    path: str | Path,
    *,
    sample_rate: int = _SAMPLE_RATE,
    hop_ms: int = 10,
    floor: float = 800.0,
    rise_factor: float = 2.5,
    min_gap_ms: int = 50,
    history: int = 10,
) -> list[int]:
    """Detect transient onsets in a local media file; return millisecond offsets.

    An onset is an RMS frame (``hop_ms`` long) whose energy exceeds both an
    absolute ``floor`` and ``rise_factor`` x the median of the previous
    ``history`` frames. Onsets closer than ``min_gap_ms`` are merged.
    """
    if hop_ms <= 0 or min_gap_ms < 0 or history <= 0:
        raise ValueError("hop_ms/min_gap_ms/history must be positive")
    hop = max(1, int(sample_rate * hop_ms / 1000))
    rms = _frame_rms(decode_pcm16_mono(path, sample_rate=sample_rate), hop=hop, sample_rate=sample_rate)
    onsets: list[int] = []
    last = -min_gap_ms
    for i, energy in enumerate(rms):
        if energy < floor:
            continue
        prev = rms[max(0, i - history):i]
        baseline = statistics.median(prev) if prev else 0.0
        if baseline and energy < rise_factor * baseline:
            continue
        ms = i * hop_ms
        if ms - last < min_gap_ms:
            continue
        onsets.append(ms)
        last = ms
    return onsets


def spectrogram_png(
    path: str | Path,
    out: str | Path,
    *,
    size: str = "640x360",
    start_ms: int | None = None,
    duration_ms: int | None = None,
) -> Path:
    """Render a single spectrogram PNG from a local file via ffmpeg."""
    src = require_local_file(path)
    exe = require_ffmpeg()
    if duration_ms is not None and duration_ms <= 0:
        raise ValueError("duration_ms must be positive")
    cmd = [exe, "-v", "error"]
    if start_ms:
        cmd += ["-ss", f"{max(0, start_ms) / 1000:.3f}"]
    if duration_ms:
        cmd += ["-t", f"{duration_ms / 1000:.3f}"]
    import re
    if not re.fullmatch(r"[1-9]\d{0,3}x[1-9]\d{0,3}", size):
        raise ValueError("invalid dimensions")
    cmd += ["-protocol_whitelist", "file", "-i", str(src)]
    cmd += ["-lavfi", f"showspectrumpic=s={size}", "-frames:v", "1", "-n", str(png_destination(out))]
    subprocess.run(cmd, capture_output=True, timeout=120, check=True)
    dest = Path(out)
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError(f"spectrogram output not produced: {dest}")
    return dest
