"""Two-stage local video scout: boundary-free V-JEPA 2 (optional) + stdlib grid fallback.

Local files only — no URLs, no uploads. Stage 1 scans a video cheaply to locate
semantic motion and state-change timestamps, skipping static stretches, then
extracts medium-resolution (default 768 px) PNG overview frames for a multimodal
Stage-2 inspector (with full-res zoom reserved for Round-2 OCR/detail via watch.py).

Backends:
- ``vjepa2``: boundary-free 2-frame tubelets of ``facebook/vjepa2-vitl-fpc64-256``
  (FP16 on Apple Silicon MPS, ~0.78 GB peak VRAM in a short-lived subprocess so a
  resident LLM server stays warm with zero KV eviction). Fuses global cosine delta
  and 4x4 coarse spatial region delta with adaptive latent deduplication.
- ``grid``: zero-dependency CPU fallback decoding a 16x16 RGB24 stream via ffmpeg
  and scoring the top-5% changed spatial cells with cosine deduplication.

Examples::

    python3 -m video_watch.scout input.mp4 --backend auto --max-frames 12
    python3 -m video_watch.scout input.mp4 --backend grid --out-dir keyframes --max-side 768
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from .audio_forensics import require_ffmpeg, require_local_file
from .media import probe

DEFAULT_MODEL = "facebook/vjepa2-vitl-fpc64-256"
DEFAULT_MAX_SIDE = 768


def auto_fps(duration_s: float) -> float:
    if duration_s <= 120.0:
        return 2.0
    if duration_s <= 600.0:
        return 1.0
    return 0.5


def auto_max_frames(duration_s: float) -> int:
    if duration_s <= 60.0:
        return 8
    if duration_s <= 180.0:
        return 12
    return 16


def _robust_z(scores: list[float]) -> list[float]:
    if not scores:
        return []
    med = statistics.median(scores)
    mad = statistics.median(abs(s - med) for s in scores) + 1e-6
    scale = 1.4826 * mad
    return [(s - med) / scale for s in scores]


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def select_peaks(
    scores: list[float],
    times: list[float],
    *,
    max_frames: int = 12,
    min_gap_s: float = 2.0,
    z_thresh: float = 1.2,
    embeddings: list[list[float]] | None = None,
    dedup_cos: float = 0.985,
) -> list[dict]:
    """Select salient timestamps via MAD z-score, NMS gap cooldown and latent dedup."""
    if not times or len(scores) != len(times):
        return []
    z = _robust_z(scores)
    picked = [{
        "t_s": round(float(times[0]), 2),
        "score": round(float(scores[0]), 4),
        "z": round(float(z[0]), 2),
        "reason": "start_anchor",
    }]
    kept_embs: list[list[float]] = [embeddings[0]] if embeddings is not None else []

    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    for idx in order:
        if len(picked) >= max_frames:
            break
        if z[idx] < z_thresh and len(picked) >= min(4, max_frames):
            break
        t = float(times[idx])
        if any(abs(t - p["t_s"]) < min_gap_s for p in picked):
            continue
        if embeddings is not None and kept_embs:
            emb = embeddings[idx]
            if max(_dot(emb, e) for e in kept_embs) >= dedup_cos:
                continue
            kept_embs.append(emb)
        picked.append({
            "t_s": round(t, 2),
            "score": round(float(scores[idx]), 4),
            "z": round(float(z[idx]), 2),
            "reason": "state_change",
        })

    picked.sort(key=lambda d: d["t_s"])
    return picked


def _decode_raw_rgb(src: Path, start: float, end: float, fps: float, size: int) -> tuple[bytes, int, list[float]]:
    exe = require_ffmpeg()
    length = max(0.2, float(end) - float(start))
    cmd = [
        exe, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
        "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{length:.3f}",
        "-map", "0:V:0", "-an",
        "-vf", f"fps={fps},scale={size}:{size}:flags=bilinear",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, timeout=300, check=True).stdout
    frame_bytes = size * size * 3
    n = len(raw) // frame_bytes
    if n == 0:
        raise ValueError("no video frames decoded in requested interval")
    times = [float(start) + i / float(fps) for i in range(n)]
    return raw[: n * frame_bytes], n, times


def score_grid_l1_bytes(raw: bytes, n: int, grid_side: int = 16) -> tuple[list[float], list[list[float]]]:
    """Zero-dependency 16x16 spatial grid top-5% L1 delta + L2-normalized descriptors."""
    stride = grid_side * grid_side * 3
    cells = grid_side * grid_side
    top_k = max(1, int(0.05 * cells))
    descs: list[list[float]] = []
    frames_u8: list[bytes] = []
    for i in range(n):
        chunk = raw[i * stride : (i + 1) * stride]
        frames_u8.append(chunk)
        norm = math.sqrt(sum(b * b for b in chunk)) + 1e-8
        descs.append([b / norm for b in chunk])

    scores = [0.0] * n
    for i in range(1, n):
        cur, prev = frames_u8[i], frames_u8[i - 1]
        cell_diffs = [
            (abs(cur[c] - prev[c]) + abs(cur[c + 1] - prev[c + 1]) + abs(cur[c + 2] - prev[c + 2])) / (3.0 * 255.0)
            for c in range(0, stride, 3)
        ]
        cell_diffs.sort(reverse=True)
        scores[i] = sum(cell_diffs[:top_k]) / top_k
    return scores, descs


def _has_cached_vjepa2(model_id: str = DEFAULT_MODEL) -> bool:
    slug = "models--" + model_id.replace("/", "--")
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub" / slug
    return hub.is_dir() and any(hub.rglob("*.safetensors"))


def _vjepa2_worker_main(payload_json: str) -> None:
    """Isolated Stage-1 V-JEPA 2 worker (exits cleanly to release 100% MPS/CUDA memory)."""
    import numpy as np
    import torch
    from transformers import VJEPA2Model

    cfg = json.loads(payload_json)
    t0 = time.monotonic()
    src = require_local_file(cfg["path"])
    start, end, fps = float(cfg["start"]), float(cfg["end"]), float(cfg["fps"])
    max_frames, min_gap_s = int(cfg["max_frames"]), float(cfg["min_gap_s"])
    model_id = str(cfg.get("model_id") or DEFAULT_MODEL)

    dec_fps = max(fps, 2.0) if (end - start) <= 180.0 else fps
    raw, n, times = _decode_raw_rgb(src, start, end, dec_fps, size=256)
    t_dec = time.monotonic() - t0
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(n, 256, 256, 3)
    if n < 2:
        frames = np.repeat(frames, 2, axis=0)
        times = [times[0], times[0]]

    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    dtype = torch.float16 if device in ("mps", "cuda") else torch.float32
    model = VJEPA2Model.from_pretrained(
        model_id, dtype=dtype, local_files_only=os.getenv("HF_HUB_OFFLINE") == "1",
    ).to(device).eval()

    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 1, 3, 1, 1)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 1, 3, 1, 1)

    n_win = len(frames) // 2
    clips = frames[: n_win * 2].reshape(n_win, 2, 256, 256, 3)
    win_times = [times[2 * i + 1] for i in range(n_win)]

    batch_size = 32 if device in ("mps", "cuda") else 8
    embs_list, grid4_list = [], []
    peak_mem_gb = 0.0
    t_enc0 = time.monotonic()
    with torch.no_grad():
        for i in range(0, n_win, batch_size):
            b_np = clips[i : i + batch_size]
            b_t = (b_np.transpose(0, 1, 4, 2, 3).astype(np.float32) / 255.0 - mean) / std
            x = torch.from_numpy(b_t).to(device=device, dtype=dtype)
            h = model(pixel_values_videos=x, skip_predictor=True).last_hidden_state.float()
            bsz, _, dim = h.shape
            g = torch.nn.functional.normalize(h.mean(dim=1), dim=-1)
            embs_list.append(g.cpu().numpy())
            h4 = h.reshape(bsz, 4, 4, 4, 4, dim).mean(dim=(2, 4))
            h4 = torch.nn.functional.normalize(h4.reshape(bsz, 16, dim), dim=-1)
            grid4_list.append(h4.cpu().numpy())
            if device == "mps":
                peak_mem_gb = max(peak_mem_gb, torch.mps.current_allocated_memory() / 1e9)
            elif device == "cuda":
                peak_mem_gb = max(peak_mem_gb, torch.cuda.max_memory_allocated() / 1e9)
    if device == "mps":
        torch.mps.synchronize()
    elif device == "cuda":
        torch.cuda.synchronize()
    t_enc = time.monotonic() - t_enc0

    embs = np.concatenate(embs_list, axis=0)
    grid4 = np.concatenate(grid4_list, axis=0)

    g_delta = [0.0] * n_win
    r_delta = [0.0] * n_win
    if n_win > 1:
        g_arr = 1.0 - np.sum(embs[1:] * embs[:-1], axis=-1)
        d16 = 1.0 - np.sum(grid4[1:] * grid4[:-1], axis=-1)
        r_arr = np.partition(d16, -2, axis=1)[:, -2:].mean(axis=1)
        g_delta[1:] = [float(v) for v in g_arr]
        r_delta[1:] = [float(v) for v in r_arr]

    gz = _robust_z(g_delta)
    rz = _robust_z(r_delta)
    fused = [min(max(a, 0.0), 25.0) + 0.65 * min(max(b, 0.0), 25.0) for a, b in zip(gz, rz)]
    keyframes = select_peaks(
        fused, win_times,
        max_frames=max_frames,
        min_gap_s=min_gap_s,
        z_thresh=1.0,
        embeddings=embs.tolist(),
        dedup_cos=0.985,
    )
    print(json.dumps({
        "backend": "vjepa2",
        "model": model_id,
        "device": device,
        "fps": dec_fps,
        "windows": n_win,
        "decode_s": round(t_dec, 3),
        "encode_s": round(t_enc, 3),
        "stage1_seconds": round(time.monotonic() - t0, 3),
        "peak_vram_gb": round(peak_mem_gb, 3),
        "keyframes": keyframes,
    }))


def _run_vjepa2_subprocess(
    src: Path, start: float, end: float, fps: float, max_frames: int, min_gap_s: float, model_id: str, offline: bool,
) -> dict:
    env = os.environ.copy()
    if offline:
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    payload = json.dumps({
        "path": str(src), "start": start, "end": end, "fps": fps,
        "max_frames": max_frames, "min_gap_s": min_gap_s, "model_id": model_id,
    })
    repo_root = str(Path(__file__).resolve().parents[1])
    cmd = [
        sys.executable, "-c",
        "import sys; sys.path.insert(0, sys.argv[1]); from video_watch.scout import _vjepa2_worker_main; _vjepa2_worker_main(sys.argv[2])",
        repo_root, payload,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=env)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[-400:] or "vjepa2 worker failed")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def extract_overview_png(src: Path, out: Path, *, at_s: float, max_side: int | None = DEFAULT_MAX_SIDE) -> Path:
    """Extract a medium-res PNG keyframe via ffmpeg (avoids sending full-res 4K/1080p PNGs in Stage 2A)."""
    exe = require_ffmpeg()
    cmd = [exe, "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-ss", f"{max(0.0, at_s):.3f}", "-i", str(src)]
    if max_side is not None:
        if max_side <= 0:
            raise ValueError("max_side must be positive")
        cmd += ["-vf", f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease"]
    cmd += ["-frames:v", "1", "-update", "1", "-n", str(out)]
    subprocess.run(cmd, capture_output=True, timeout=60, check=True)
    if not out.is_file() or out.stat().st_size == 0:
        raise RuntimeError(f"keyframe PNG not written: {out}")
    return out


def scout_video(
    path: str | Path,
    *,
    start: float = 0.0,
    end: float | None = None,
    backend: str = "auto",
    fps: float | None = None,
    max_frames: int | None = None,
    min_gap_s: float | None = None,
    model_id: str = DEFAULT_MODEL,
    out_dir: str | Path | None = None,
    max_side: int | None = DEFAULT_MAX_SIDE,
    allow_download: bool = False,
) -> dict:
    """Scan a local video in Stage 1 and return salient timestamps (plus optional overview PNGs)."""
    src = require_local_file(path)
    if backend not in ("auto", "vjepa2", "grid"):
        raise ValueError(f"unsupported backend: {backend!r}")
    meta = probe(src)
    duration_total = float((meta.get("format") or {}).get("duration") or 0.0)
    if duration_total <= 0:
        raise ValueError("unreadable video duration")
    use_end = duration_total if end is None else float(end)
    if not (0.0 <= start < use_end <= duration_total + 0.05):
        raise ValueError("require 0 <= start < end <= duration")

    span = use_end - start
    use_fps = float(fps) if fps else auto_fps(span)
    use_max = int(max_frames) if max_frames else auto_max_frames(span)
    use_gap = float(min_gap_s) if min_gap_s is not None else max(1.0, span / (use_max * 2.5))

    res: dict | None = None
    fallback_reason: str | None = None
    if backend in ("auto", "vjepa2"):
        if backend == "vjepa2" or _has_cached_vjepa2(model_id):
            try:
                res = _run_vjepa2_subprocess(
                    src, start, use_end, use_fps, use_max, use_gap, model_id, offline=not allow_download,
                )
            except Exception as exc:
                if backend == "vjepa2":
                    raise
                fallback_reason = str(exc)
        else:
            fallback_reason = "vjepa2 weights not cached locally"

    if res is None:
        t0 = time.monotonic()
        raw, n, times = _decode_raw_rgb(src, start, use_end, use_fps, size=16)
        t_dec = time.monotonic() - t0
        t_sc = time.monotonic()
        scores, descs = score_grid_l1_bytes(raw, n, grid_side=16)
        keyframes = select_peaks(
            scores, times,
            max_frames=use_max,
            min_gap_s=use_gap,
            z_thresh=1.2,
            embeddings=descs,
            dedup_cos=0.985,
        )
        res = {
            "backend": "grid",
            "model": "grid_l1_16x16",
            "device": "cpu",
            "fps": use_fps,
            "windows": n,
            "decode_s": round(t_dec, 3),
            "encode_s": round(time.monotonic() - t_sc, 3),
            "stage1_seconds": round(time.monotonic() - t0, 3),
            "peak_vram_gb": 0.0,
            "keyframes": keyframes,
        }
        if fallback_reason:
            res["fallback_reason"] = fallback_reason

    if out_dir is not None:
        dest_dir = Path(out_dir).expanduser()
        if "://" in str(out_dir):
            raise ValueError("local output directory only")
        dest_dir.mkdir(parents=True, exist_ok=True)
        for i, kf in enumerate(res["keyframes"], 1):
            out_png = dest_dir / f"kf_{i:02d}_{int(round(kf['t_s'] * 1000))}ms.png"
            extract_overview_png(src, out_png, at_s=kf["t_s"], max_side=max_side)
            kf["output"] = str(out_png)
            kf["bytes"] = out_png.stat().st_size

    return {
        "status": "ok",
        "source": str(src),
        "duration_s": round(span, 3),
        "realtime_x": round(span / max(0.01, res["stage1_seconds"]), 1),
        "max_side": max_side,
        **res,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Stage-1 local video scout (V-JEPA 2 or zero-ML grid fallback).")
    p.add_argument("input", help="local video file (no URLs)")
    p.add_argument("--start", type=float, default=0.0, help="start second")
    p.add_argument("--end", type=float, help="end second")
    p.add_argument("--backend", choices=["auto", "vjepa2", "grid"], default="auto")
    p.add_argument("--fps", type=float, help="sampling FPS (auto adapts to duration)")
    p.add_argument("--max-frames", type=int, help="maximum keyframes to select")
    p.add_argument("--max-side", type=int, default=DEFAULT_MAX_SIDE, help="max PNG side px (default 768)")
    p.add_argument("--out-dir", help="optional directory to write timestamped overview PNGs")
    p.add_argument("--allow-download", action="store_true", help="allow downloading V-JEPA 2 weights if not cached")
    args = p.parse_args(argv)
    try:
        result = scout_video(
            args.input,
            start=args.start,
            end=args.end,
            backend=args.backend,
            fps=args.fps,
            max_frames=args.max_frames,
            out_dir=args.out_dir,
            max_side=args.max_side,
            allow_download=args.allow_download,
        )
    except (ValueError, FileNotFoundError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
