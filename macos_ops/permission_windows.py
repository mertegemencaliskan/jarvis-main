"""Live permission-window monitor (System Events / TCC), fail-closed.

Checks that a helper window lives on Desktop 1 only; any uncertainty
returns False so the caller refuses to act. The probe can be injected for tests.
"""
from __future__ import annotations

def is_on_desktop_1(probe) -> bool:
    """probe() -> dict like {"desktop": 1, "visible": True} or raises."""
    try:
        info = probe()
    except Exception:
        return False
    return isinstance(info, dict) and info.get("desktop") == 1 and info.get("visible") is True

def require_desktop_1(probe) -> None:
    if not is_on_desktop_1(probe):
        raise RuntimeError("permission window not confirmed on Desktop 1; failing closed")


def live_probe():
    """Read window counts only. Require one display and an ordinary first Space."""
    import json
    import subprocess

    def query(*args):
        return subprocess.check_output(args, text=True, timeout=3).strip()

    def space():
        displays = json.loads(query("yabai", "-m", "query", "--displays"))
        if len(displays) != 1:
            raise RuntimeError("ambiguous display")
        current = json.loads(query("yabai", "-m", "query", "--spaces", "--space"))
        if current["is-native-fullscreen"] is not False or current["index"] != 1:
            raise RuntimeError("not Desktop 1")
        return current["id"]

    before = space()
    script = """
    tell application "System Events"
        if not UI elements enabled then return false
        repeat with p in (every application process whose visible is true)
            if (name of p as text) is in {"SecurityAgent", "UserNotificationCenter", "CoreServicesUIAgent"} then
                if (count of windows of p) > 0 then return true
            end if
        end repeat
    end tell
    return false
    """
    visible = query("/usr/bin/osascript", "-e", script) == "true"
    return {"desktop": 1, "visible": visible and before == space()}


def deliver(callback, probe=live_probe):
    require_desktop_1(probe)
    return callback()


if __name__ == "__main__":
    print("eligible" if is_on_desktop_1(live_probe) else "withheld")
