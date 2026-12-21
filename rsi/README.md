# rsi

Offline RSI (research/issue) tooling: a JSON-lines issue ledger and an
expected-vs-actual eval scorecard. Pure stdlib, no network, no LLM.

## Issue ledger — `jarvis_issues.py`

```bash
python3 rsi/jarvis_issues.py --ledger logs/issues.jsonl add --title "flaky test" --status open
python3 rsi/jarvis_issues.py --ledger logs/issues.jsonl scorecard
# {"total": 2, "fixed": 1, "fix_rate": 0.5}
```

Library: `append_ledger`, `read_ledger`, `scorecard(records)`.

## Eval scorecard — `eval.py`

JSONL file, one case per line:

```json
{"id": "case-1", "expected": "fixed", "actual": "fixed", "title": "retry path"}
{"id": "case-2", "expected": "fixed", "actual": "open"}
```

A case passes when `expected` exactly equals `actual`.

```bash
python3 rsi/eval.py evals/cases.jsonl
# {
#   "confusion": {"fixed": {"fixed": 1, "open": 1}},
#   "failed": 1, "malformed": [], "pass_rate": 0.5,
#   "passed": 1, "total": 2
# }
```

Library: `read_eval(path)`, `scorecard(records)` (returns `total`,
`passed`, `failed`, `pass_rate`, `confusion`, `malformed`).

## Tests

```bash
python3 -m unittest discover -s tests -v   # tests/test_eval.py + test_main.py
```
