<p align="center">
  <img src="docs/hero.png" width="100%" alt="Jarvis Main · 24/7 local AI operator blueprint for Apple Silicon">
</p>

<p align="center">
  <a href="https://github.com/mertegemencaliskan/jarvis-main/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/mertegemencaliskan/jarvis-main?color=4c8dff"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Apple%20Silicon-black">
  <a href="tests/"><img alt="Tests" src="https://img.shields.io/badge/tests-22%20passing-238636"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

**Jarvis Main** is an Apple Silicon blueprint for running a local AI assistant around the clock. Start with one component, test it offline, then connect it to your own runtime.

- **Review changes before applying them.** Restrict access with a Seatbelt profile and check staged files against a manifest.
- **Switch models without partial writes.** Choose fast or quality for the next start. Limit SSD cache size and daily writes separately.
- **Leave permissions to the owner.** Check for a visible system dialog on Desktop 1 before delivering a prompt.
- **Check what happened.** Measure audio onsets, inspect video frames and compare expected results with actual results offline.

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
