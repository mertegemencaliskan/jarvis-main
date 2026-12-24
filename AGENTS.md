# Jarvis Main for agents

Start with the [README](README.md) and [details](docs/DETAILS.md). Work in a fresh checkout or inspect existing changes first.

## Local verification

Use Python 3.10+ on macOS. Install FFmpeg with ffprobe for the media tests. The tests need no model weights.

```bash
python3 -m unittest discover -s tests -v
```

Expect 22 tests. Report failures and skips separately. Stop before live integration if a check fails.

## Operating boundaries

- Start with guard/README.md. Use trusted staging, an independent backup and a stopped target. Keep --apply out of setup.
- Review guard/gateway.sb.example before adapting it. Preserve outbound denial.
- Use inference/jarvis_model_switch.py with a scratch --state for testing. Never replace an active pointer or restart a model during setup.
- Review the external volume and both cache limits before running inference/splash_serve.sh.
- Preview the service plist only. Never install a LaunchAgent, grant Full Disk Access or respond to a permission dialog on the user’s behalf.
- Use synthetic local media and disposable RSI ledgers. Keep real recordings and operator logs outside the repository.

## Handoff

Report the checkout, prerequisites, test totals and any changes made. Identify untested hardware.
Keep screenshots synthetic and inspect both themes. Update the static tests badge if the suite changes.
