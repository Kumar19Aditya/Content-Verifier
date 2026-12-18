"""Fail if quality is below the saved baseline (no LLM calls).

    cd backend && ../.venv/Scripts/python ../eval/check_quality.py

Recomputes every quality measure from the database and the local models (eval/run.py
without --live), then compares with eval/baseline.json. A measure may drop by at most 0.02
(one question in about fifty) before the check fails.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from metrics import regressions  # noqa: E402

BASELINE = ROOT / "eval" / "baseline.json"
RESULTS = ROOT / "eval" / "results" / "metrics.json"


def main() -> int:
    if not BASELINE.exists():
        print("No baseline yet: run eval/run.py --save-baseline first.")
        return 1
    code = subprocess.call(
        [sys.executable, str(ROOT / "eval" / "run.py")],
        cwd=ROOT / "backend",
        stdout=subprocess.DEVNULL,
    )
    if code != 0:
        print("Evaluation failed to run.")
        return code
    current = json.loads(RESULTS.read_text("utf-8"))
    baseline = json.loads(BASELINE.read_text("utf-8"))
    problems = regressions(current, baseline)
    for name in baseline:
        print(
            f"  {name:<28} {current.get(name, float('nan')):.3f}  (baseline {baseline[name]:.3f})"
        )
    if problems:
        print("\nQUALITY BELOW BASELINE:\n  " + "\n  ".join(problems))
        return 1
    print("\nQuality is at or above the baseline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
