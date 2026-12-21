# jarvis-main

> **Reference blueprint for Apple Silicon — PRs welcome, no 1:1 setup support**
> A collection of small, offline, dependency-light building
> blocks: a deny-by-default guard, an atomic dual-model switch, macOS
> service/permission helpers, video/audio forensics helpers, and an RSI
> issue ledger. Adapt the placeholders to your own setup; there is no
> turnkey installer.

## Quickstart

```bash
python3 -m unittest discover -s tests -v
python3 guard/core_apply.py STAGING_DIR TARGET_DIR            # dry-run
python3 guard/core_apply.py STAGING_DIR TARGET_DIR --apply
python3 inference/jarvis_model_switch.py fast --config inference/config.example.json
python3 rsi/jarvis_issues.py --ledger logs/issues.jsonl add --title "first issue"
python3 rsi/jarvis_issues.py --ledger logs/issues.jsonl scorecard
```

## Layout

```mermaid
flowchart TD
  subgraph guard
    SB[gateway.sb.example]
    CA[core_apply.py transactional + rollback]
  end
  subgraph inference
    SW[jarvis_model_switch.py atomic]
    SH[splash_serve.sh SSD-capped cache]
  end
  subgraph macos_ops
    SVC[jarvis_service.py LaunchAgent]
    PW[permission_windows.py Desktop 1 only, fail-closed]
  end
  subgraph video_watch
    MED[media.py] --> AF[audio_forensics.py] --> W[watch.py ms + zoom]
  end
  RSI[rsi/jarvis_issues.py ledger + scorecard]
```

## Safety notes

- Guard: deny-by-default Seatbelt template, explicit outbound denial.
- `core_apply` dry-runs first, backs up, verifies, and rolls back on
  failure. Never apply over a live tree unverified.
- Model switch writes a temp file, fsyncs, then atomically renames.
- Permission helpers fail closed: unconfirmed window = refuse.
- Everything runs offline; paths, hostnames, and model names are
  placeholders (`YOUR_FAST_MODEL_ID`, `/Volumes/YOUR_EXTERNAL_SSD`).

## Verification

Install FFmpeg including ffprobe for the media tests. The integration
suite creates a short local clip, checks an onset near 1000 ms, probes
streams, and renders a spectrogram, frame and crop. Additional tests cover
rollback, denied delivery, profile selection and scorecard calculation.

## License

MIT — see `LICENSE`.

## Connect the components

Use Python 3.10+ on macOS. Run tests before installing any services.
Read [the staging contract](guard/README.md) before preparing a request.
The sandbox is a starting profile and needs explicit runtime permissions.

1. Install two compatible local models in Splash. Copy the example to
   `inference/config.json`, fill in the IDs, and run the switch command
   above with that file. Select `fast` or `quality`. The pointer takes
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
