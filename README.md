<p align="center">
  <img src="docs/hero.png" width="100%" alt="Jarvis Main · 24/7 local AI operator blueprint for Apple Silicon">
</p>

<p align="center">
  <a href="https://github.com/mertegemencaliskan/jarvis-main/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/mertegemencaliskan/jarvis-main?color=4c8dff"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Apple%20Silicon-black">
  <a href="tests/"><img alt="Tests" src="https://img.shields.io/badge/tests-25%20passing-238636"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

**Jarvis Main** is an Apple Silicon blueprint for running a local AI assistant around the clock. Start with one component, test it offline, then connect it to your own runtime.

- **Review changes before applying them.** Restrict access with a Seatbelt profile and check staged files against a manifest.
- **Switch models without partial writes.** Choose fast or quality for the next start. Limit SSD cache size and daily writes separately.
- **Leave permissions to the owner.** Check for a visible system dialog on Desktop 1 before delivering a prompt.
- **Check what happened.** Measure audio onsets, inspect video frames and compare expected results with actual results offline.

## Hardware & measured speeds

**Host:** Apple M5 Pro · 18-core CPU (6P + 12E) · 20-core GPU (Metal 4) · 48 GB unified memory · macOS 27.2 · Splash 1.9.1 · external USB4 NVMe SSD prompt cache (`80G` quota, `50G/day` cap). One resident model at a time under a `32G` Metal cap.

| Model | Quant + Draft | Context & KV | Metal RAM | Measured decode (tok/s) | Status |
| --- | --- | --- | --- | --- | --- |
| **Muse Glimmer 1.5 30B** | `UD-Q4_K_XL` + `mmproj-BF16` + `DFlash2` | `1024K` · `INT8` (`1.54M` tokens) | `22.5 GB` | `47.4` prose · `87.3` tools · `45.8` vision | **Default** (native video + image + PDF) |
| **Qwen4-35B-A3B** | `UD-Q4_K_XL` + `mmproj-BF16` + `DFlash2-Agent` | `1024K` · `NVFP4` (`946K` tokens) | `27.3 GB` | `91.7` prose · `265.6` tools · `129.1` vision<sup>1</sup> | **Fast fallback** (MoE, 3B active) |
| **Qwen3.8-27B** | `OptiQ-4bit` + `DFlash2` *(Splash 1.7.5)* | `256K` · `INT8` (`262K`, `0` spill) | `23.9 GB` | `52.6–81.9` peak · `31.5–35.0` @ 93 W | Previous resident |
| **Qwen3.8-Flash-Next** | `IQ3_XXS` (`75.8 GB`) + `DFlash2` | On-demand slot (`27G` cap) | SSD-streamed | Not benchmarked — slower than resident on 48 GB | Retired (needs ≥96 GB RAM) |

<sub><sup>1</sup> Earlier MLX `Qwen4-35B-A3B-4bit` + `DFlash2-Agent` measured `183–230 tok/s` on Python/JSON loops (`165.7 tok/s` at 16.5K context) before moving to `UD-Q4_K_XL`.</sub>

### Exact Splash config

Shared flags for both 1M-context resident profiles (`glimmer` and `qwen4`):

```bash
--port 8000 --max-context 1024K --max-memory 32G --max-concurrent-requests 3 \
--idle-release off --persistent-cache --cache-dir /Volumes/YOUR_SSD/splash_cache \
--max-cache-disk 80G --max-cache-disk-writes 50G --cache-history-spacing 64K \
--default-reasoning-effort none --thinking-token-budget 12288 --strict-thinking auto \
--no-webui --offline
```

Model-specific flags (pass alongside the shared flags above):

```bash
# Muse Glimmer 1.5 30B (dense; omit Qwen4-only --ple-file-cache / --state-format / --cached-states)
splash serve \
  --model unsloth/Muse-Glimmer-1.5-30B-GGUF:UD-Q4_K_XL \
  --model-dir /path/to/muse_glimmer_1_5_30b_ud_q4_k_xl \
  --mmproj /path/to/mmproj-Muse-Glimmer-1.5-30B-BF16.gguf \
  --draft-model /path/to/meta-models/Muse-Glimmer-1.5-30B-assistant \
  --kv-format int8

# Qwen4-35B-A3B (MoE; streams 11.5 GB PLE table from SSD via --ple-file-cache on)
splash serve \
  --model unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_XL \
  --model-dir /path/to/qwen4_35b_a3b_ud_q4_k_xl \
  --mmproj /path/to/mmproj-BF16.gguf \
  --draft-model /path/to/dari-ai/Qwen4-35B-A3B-DFlash2-Agent \
  --kv-format nvfp4 --ple-file-cache on --state-format bf16 --cached-states int8
```

For **Qwen3.8-27B** (`Splash 1.7.5`), use `mlx-community/Qwen3.8-27B-OptiQ-4bit` + `incoai/Qwen3.8-27B-DFlash2` with `--max-context 256K --max-memory 31G --kv-format int8 --cached-states int8`.

### Two-stage video scouting (`V-JEPA 2` → `Muse Glimmer 1.5`)

On long videos, feeding raw `video/mp4` straight into a 30B VLM burns tens of thousands of prefill tokens. [video_watch/scout.py](video_watch/scout.py) — also published as a standalone, VLM-agnostic package with benchmark charts and reproducible scripts at **[mertegemencaliskan/jepa-scout](https://github.com/mertegemencaliskan/jepa-scout)** — adds a lightweight Stage-1 latent scout (`facebook/vjepa2-vitl-fpc64-256` FP16 on MPS, zero-ML `grid` fallback) in front of Muse Glimmer 1.5 + Round-2 full-res zoom, measured on the same 48 GB M5 Pro while Splash stayed resident and warm:

| Clip | Native `video/mp4` → Glimmer | Stage-1 `V-JEPA 2` Scout + `768px` PNGs → Glimmer | Token win | Speed win |
| --- | --- | --- | --- | --- |
| **39 s motion graphics** (`1080p`) | `10,048` tok · `44.8 s` TTFT | `3,470` tok · `8.9 s` (`1.5 s` scout + `7.4 s` TTFT, 8 frames) | **2.9× fewer** | **5.0× faster** |
| **108 s mobile UI** | `24,565` tok · `108.8 s` TTFT | `3,887` tok · `10.5 s` (`2.9 s` scout + `7.6 s` TTFT, 10 frames) | **6.3× fewer** | **10.4× faster** |
| **600 s (10 min)** (`720p`) | `78,169` tok · timed out `>300 s` | `6,776` tok · `~35 s` (`16 frames`) + `2` full-res zooms (`2,583` tok, `7.9 s`) | **11.5× fewer** | **Finishes vs. timeout** |

Three empirical rules that made it work:
- **Keep Splash warm:** `V-JEPA 2 ViT-L` FP16 peaks at **`0.78 GB` MPS VRAM** inside an ephemeral subprocess (25–42× real-time) — no need to unload the `22.5 GB` 30B model or flush its KV cache.
- **Boundary-free 2-frame tubelets (not 16-frame chunks):** Bidirectional attention inside 16-frame chunks creates false spikes at chunk seams. Independent 2-frame tubelets fusing global + `4×4` region cosine delta remove seams, raise signal-to-noise **3×** over pixel-diff under camera pan/flicker (`25.3×` vs `8.5×` on gameplay; `19.9×` vs `6.0×` on synthetic pan+flicker), and reach **5/5** state-change recall.
- **Never send full-res PNGs for Stage-2 overview:** 8 full-res `1080p` PNGs cost **`21,758` tokens (`51.7 s` TTFT)** — 2.2× *worse* than native MP4. Send **`768px` overview PNGs** (`~400` tok/frame), then pull full-res crops only in Round 2 (`video_watch/watch.py`) for OCR or fine detail.

## Install

### Ask your AI agent

```text
Set up a local checkout of https://github.com/mertegemencaliskan/jarvis-main on this Mac.
Follow AGENTS.md and run python3 -m unittest discover -s tests -v after checking prerequisites.
Check for Python 3.10+, FFmpeg and ffprobe. Show me the test results and explain
how rollback, model selection and Desktop 1 checks work. Leave services, models,
permissions and live files unchanged.
```

### Manual quickstart

Use Python 3.10+ on macOS. Install FFmpeg with ffprobe for the media tests. The tests need no model weights.

```bash
git clone https://github.com/mertegemencaliskan/jarvis-main.git
cd jarvis-main
python3 -m unittest discover -s tests -v
```

## A closer look

### Architecture

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture-dark.png">
    <img src="docs/architecture-light.png" width="100%" alt="Seatbelt, verified updates, local inference, supervised macOS delivery and offline evaluation">
  </picture>
</p>

The diagram shows how to compose these independent tools. A single resident model with
a million-token context is a deployment target. Check model support and available memory
before choosing a context window. The service wrapper cannot grant Full Disk Access (FDA).

### What each folder protects

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/subsystems-dark.png">
    <img src="docs/subsystems-light.png" width="100%" alt="Five directories covering rollback, profile consistency, permission checks, media and evaluation">
  </picture>
</p>

The prompt check uses Space and display state. An OLED workspace on another Space stays
undisturbed because delivery requires Desktop 1. The code does not detect panel technology.

### Can it hear five closely spaced clicks?

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/forensics-dark.png">
    <img src="docs/forensics-light.png" width="100%" alt="Waveform and log-Mel plot with detected clicks at 500, 850, 1100, 1280 and 1400 ms">
  </picture>
</p>

[Audio forensics](video_watch/audio_forensics.py) decoded a synthetic 1.6-second clip to
16 kHz mono PCM. Its `transient_onsets_ms` returned all five offsets exactly. The clicks
land on the detector’s 10 ms grid, so **0 ms error** applies only to this fixture.

The figure plots the same samples as a waveform and a 100-band log-Mel transform
(256-sample Hann window, 25-sample stride). The module’s own `spectrogram_png` uses
FFmpeg’s standard spectrum view.

## Connect the components

Use Python 3.10+ on macOS. Run tests before installing any services.
Read [the staging contract](guard/README.md) before preparing a request.
The sandbox is a starting profile and needs explicit runtime permissions.

1. Install two compatible local models in Splash. Copy `inference/config.example.json` to
   `inference/config.json`, fill in the IDs, and run `python3 inference/jarvis_model_switch.py fast --config inference/config.json`. Select `fast` or `quality`. The pointer takes
   effect on the next server start.
2. Set `VOLUME` to a mounted external volume, then run
   `bash inference/splash_serve.sh`. The sample limits disk cache to
   8G and cache writes to 12G/day. Point your OpenClaw provider at
   `http://127.0.0.1:8000/v1` with the selected model ID.
3. Preview a supervised LaunchAgent with
   `python3 macos_ops/jarvis_service.py --program /absolute/path/to/wrapper`.
   The wrapper should run the gateway in the foreground. Review the plist
   before using `--install`, which only writes the file. The OS controls
   Full Disk Access separately. No permission is granted by this script.
4. The optional delivery gate requires yabai and System Events access.
   It checks for visible system dialog processes on a single display,
   refuses fullscreen and ambiguous Spaces, and never clicks a prompt.
   This heuristic cannot classify every TCC prompt or prevent a Space
   change after the check. Keep callbacks short and non-sensitive.

See [media analysis](video_watch/README.md) and [offline evaluation](rsi/README.md).

## Verify a change

Follow the [staging contract](guard/README.md) with a stopped, backed-up target.
Preview with `python3 guard/core_apply.py STAGING_DIR TARGET_DIR`. Review the
manifest before adding `--apply`. Rollback covers caught replacement failures.
Keep an independent backup for power loss.

To try the offline ledger in a disposable directory, run from the repository root.

```bash
demo="$(mktemp -d)"
python3 rsi/jarvis_issues.py --ledger "$demo/issues.jsonl" add --title "Check audio timing"
python3 rsi/jarvis_issues.py --ledger "$demo/issues.jsonl" scorecard
```

Contributions are welcome. This blueprint requires local configuration and comes without individual setup support.

## For agents

Read [AGENTS.md](AGENTS.md) for setup and verification or [llms.txt](llms.txt) for a short overview.

[MIT license](LICENSE)
