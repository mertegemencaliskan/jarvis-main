import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guard import core_apply
from inference import jarvis_model_switch as switch
from macos_ops import permission_windows as pw
from video_watch import watch, audio_forensics as af
from rsi import jarvis_issues as issues

class CoreApplyTests(unittest.TestCase):
    def test_dry_run_and_apply(self):
        with tempfile.TemporaryDirectory() as td:
            staging, target = Path(td) / "s", Path(td) / "t"
            (staging / "files").mkdir(parents=True); target.mkdir()
            (staging / "request.json").write_text(json.dumps({"sha256": {"app.txt": core_apply.hashlib.sha256(b"v1").hexdigest()}}))
            (staging / "files" / "app.txt").write_text("v1")
            (staging / "READY").write_text("")
            self.assertEqual(core_apply.apply(staging, target, apply_changes=False)["status"], "dry_run")
            self.assertEqual(core_apply.apply(staging, target, apply_changes=True)["status"], "applied")
            self.assertEqual((target / "app.txt").read_text(), "v1")

class SwitchTests(unittest.TestCase):
    def test_atomic_switch(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / "state" / "profile.json"
            r = switch.switch("fast", {"fast": {"model": "m1"}}, state)
            self.assertEqual(r["status"], "switched")
            self.assertEqual(json.loads(state.read_text())["active"], "fast")
            self.assertEqual(switch.switch("nope", {}, state)["status"], "rejected")

class PermissionTests(unittest.TestCase):
    def test_fail_closed(self):
        self.assertFalse(pw.is_on_desktop_1(lambda: {"desktop": 2, "visible": True}))
        self.assertFalse(pw.is_on_desktop_1(lambda: (_ for _ in ()).throw(RuntimeError("x"))))
        self.assertTrue(pw.is_on_desktop_1(lambda: {"desktop": 1, "visible": True}))

class VideoWatchTests(unittest.TestCase):
    def test_frame_and_zoom(self):
        self.assertEqual(watch.frame_at(1000, 30), 30)
        self.assertEqual(watch.zoom_window(1000, 2000)["start_ms"], 0)
    def test_transients(self):
        samples = b"\x00\x00" * 10 + b"\xff\x7f" * 5
        self.assertTrue(af.detect_transients(samples))

class RsiTests(unittest.TestCase):
    def test_ledger_scorecard(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "issues.jsonl"
            issues.append_ledger(ledger, {"title": "a", "status": "fixed"})
            issues.append_ledger(ledger, {"title": "b", "status": "open"})
            self.assertEqual(issues.scorecard(issues.read_ledger(ledger))["fix_rate"], 0.5)

if __name__ == "__main__":
    unittest.main()

class RecoveryTests(unittest.TestCase):
    def test_rollback_on_second_write(self):
        from unittest.mock import patch
        import os
        with tempfile.TemporaryDirectory() as td:
            s, t = Path(td)/"s", Path(td)/"t"
            (s/"files").mkdir(parents=True)
            t.mkdir()
            (s/"READY").touch()
            (t/"a").write_text("old")
            for f in ("a", "b"):
                (s/"files"/f).write_text("new")
            manifest = {f: core_apply._hash(s/"files"/f) for f in ("a","b")}
            (s/"request.json").write_text(json.dumps({"sha256": manifest}))
            replace = os.replace
            def fail(src,dst):
                if dst == t/"b":
                    raise OSError()
                replace(src,dst)
            with patch("os.replace", side_effect=fail):
                self.assertEqual(core_apply.apply(s,t,apply_changes=True)["status"], "rolled_back")
            self.assertEqual((t/"a").read_text(),"old")
            self.assertFalse((t/"b").exists())
            self.assertTrue((s/"READY").exists())

    def test_no_delivery_on_unknown_space(self):
        with self.assertRaises(RuntimeError):
            pw.deliver(self.fail, lambda: {})

    def test_launchagent(self):
        import plistlib
        from macos_ops.jarvis_service import plist
        self.assertEqual(plistlib.loads(plist("/a&b").encode())["ProgramArguments"], ["/a&b"])
