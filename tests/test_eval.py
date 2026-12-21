import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rsi import eval as rsi_eval  # noqa: E402


def _write_jsonl(path: Path, rows) -> Path:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


class EvalTests(unittest.TestCase):
    def test_scorecard_pass_fail_and_confusion(self):
        rows = [
            {"id": "1", "expected": "fixed", "actual": "fixed"},
            {"id": "2", "expected": "fixed", "actual": "open"},
            {"id": "3", "expected": "open", "actual": "open"},
        ]
        card = rsi_eval.scorecard(rows)
        self.assertEqual(card["total"], 3)
        self.assertEqual(card["passed"], 2)
        self.assertEqual(card["failed"], 1)
        self.assertEqual(card["pass_rate"], 0.6667)
        self.assertEqual(card["confusion"]["fixed"], {"fixed": 1, "open": 1})

    def test_missing_both_fields(self):
        self.assertEqual(rsi_eval.scorecard([{}])["passed"], 0)

    def test_empty_scorecard(self):
        self.assertEqual(rsi_eval.scorecard([])["pass_rate"], 0.0)

    def test_malformed_records_reported(self):
        card = rsi_eval.scorecard([{"id": "x", "expected": "fixed"}])
        self.assertEqual(card["malformed"], ["x"])
        self.assertEqual(card["failed"], 1)

    def test_read_eval_and_cli(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write_jsonl(Path(td) / "cases.jsonl", [
                {"id": "1", "expected": "fixed", "actual": "fixed"},
                {"id": "2", "expected": "fixed", "actual": "open"},
            ])
            self.assertEqual(len(rsi_eval.read_eval(path)), 2)
            root = Path(__file__).resolve().parents[1]
            proc = subprocess.run(
                [sys.executable, "rsi/eval.py", str(path)],
                capture_output=True, text=True, timeout=30, cwd=str(root),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["pass_rate"], 0.5)
            bad = subprocess.run(
                [sys.executable, "rsi/eval.py", str(Path(td) / "missing.jsonl")],
                capture_output=True, text=True, timeout=30, cwd=str(root),
            )
            self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
