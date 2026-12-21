# video_watch

Local-file-only video/audio forensics helpers. Everything shells out to
`ffmpeg`/`ffprobe` — no network, no URLs, no uploads. Missing or
unreadable input fails closed.

## Modules

- `media.py` — `probe(path)`: ffprobe metadata (JSON) for a local file.
- `audio_forensics.py`
  - `decode_pcm16_mono(path)` — ffmpeg decode to raw mono s16le PCM.
  - `transient_onsets_ms(path, ...)` — RMS energy-rise onset detection;
    returns onset times in **milliseconds** (hop/floor/rise/gap tunable).
  - `spectrogram_png(path, out, ...)` — single PNG via `showspectrumpic`.
  - `detect_transients(samples)` — raw-PCM peak-jump helper (legacy).
- `watch.py` — `frame_at`, `zoom_window`, `parse_crop`, `extract_frame`,
  plus a CLI.
- `scout.py` — Stage-1 keyframe scout (`scout_video`, `select_peaks`): scans
  long videos with boundary-free 2-frame `V-JEPA 2` (optional FP16 subprocess,
  ~0.78 GB MPS VRAM so a resident LLM stays warm) or a zero-dependency 16×16
  `grid` fallback, deduplicates repeated states, and extracts `768px` overview
  PNGs before selective full-res Round-2 zoom.

## CLI

```bash
# Stage-1 scout: flag state changes and dump 768px overview PNGs
python3 -m video_watch.scout input.mp4 --backend auto --max-frames 12 --out-dir kfs/

# still at 1.5 s
python3 -m video_watch.watch input.mp4 --at 1500 --out frame.png

# fixed crop (ffmpeg WxH+X+Y)
python3 -m video_watch.watch input.mp4 --at 1500 --crop 320x240+160+120 --out zoom.png

# centre zoom
python3 -m video_watch.watch input.mp4 --at 1500 --zoom 2 --out zoom.png
```

Output is one JSON object: `status`, `source`, `output`, `at_ms`,
`frame`, `fps`, `crop`, `zoom`. Errors print `{"status": "error", ...}`
and exit `2`.

## Library example

```python
from video_watch.audio_forensics import transient_onsets_ms, spectrogram_png

onsets = transient_onsets_ms("clip.mp4")            # e.g. [120, 845, 1910]
spectrogram_png("clip.mp4", "spectrogram.png", size="640x360")
```

## Tests

```bash
python3 -m unittest discover -s tests -v   # includes ffmpeg fixture tests
```

Integration tests in `tests/test_video.py` generate a real fixture with
ffmpeg (sine tone + beep at 1 s) and assert onset detection, spectrogram
output, and frame/crop/zoom extraction. They skip cleanly when ffmpeg
is absent. See `tests/test_main.py` for the pure unit tests.
