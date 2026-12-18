"""Run every linter and test with one command:

    python scripts/check.py

Backend: ruff lint, ruff format check, mypy, the Groq-import rule, pytest.
Frontend: ESLint, Prettier check, Vitest, production build.
End to end: Playwright journey from letter upload to signed export (scripts/e2e.py) on an
isolated copy of the app with the offline LLM stand-in. Skip it with --skip-e2e.
Quality: eval/check_quality.py recomputes the evaluation from stored results (no LLM calls)
and fails below eval/baseline.json. Skip it with --skip-quality.
Tests need this app's private MongoDB; it is started if needed and stopped afterwards
if this script started it. Tests use throwaway databases, never the real ones.
"""

from __future__ import annotations

import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WINDOWS = sys.platform == "win32"
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
TOOLS = VENV / ("Scripts" if IS_WINDOWS else "bin")
NODE_BIN = FRONTEND / "node_modules" / ".bin"

sys.path.insert(0, str(Path(__file__).resolve().parent))

GROQ_IMPORT = re.compile(r"^\s*(import\s+groq\b|from\s+groq\b)", re.MULTILINE)
GROQ_ALLOWED = BACKEND / "app" / "llm" / "client.py"
PY_TARGETS = ["app", "tests", "worker.py", "../scripts", "../eval"]


def node_tool(name: str) -> str:
    return str(NODE_BIN / (f"{name}.cmd" if IS_WINDOWS else name))


def check_groq_imports() -> tuple[bool, str]:
    offenders = []
    for path in [
        *BACKEND.rglob("*.py"),
        *(ROOT / "scripts").rglob("*.py"),
        *(ROOT / "eval").rglob("*.py"),
    ]:
        if ".venv" in path.parts or path.resolve() == GROQ_ALLOWED.resolve():
            continue
        if GROQ_IMPORT.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(ROOT)))
    if offenders:
        return False, "Only backend/app/llm/client.py may import groq: " + ", ".join(offenders)
    return True, "Only backend/app/llm/client.py imports groq."


def run_step(name: str, args: list[str], cwd: Path) -> bool:
    print(f"\n=== {name} ===\n$ {' '.join(args)}", flush=True)
    started = time.monotonic()
    code = subprocess.call(args, cwd=cwd)
    took = time.monotonic() - started
    print(f"--- {name}: {'PASS' if code == 0 else 'FAIL'} ({took:.1f}s)", flush=True)
    return code == 0


def main() -> int:
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not VENV_PYTHON.exists():
            print("ERROR: Python virtual env missing. See README: 'Set up the backend'.")
            return 1
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        return subprocess.call([str(VENV_PYTHON), __file__, *sys.argv[1:]])

    import mongo_local

    results: list[tuple[str, bool]] = []

    def step(name: str, args: list[str], cwd: Path) -> None:
        results.append((name, run_step(name, args, cwd)))

    step("ruff lint", [str(TOOLS / "ruff"), "check", *PY_TARGETS], BACKEND)
    step("ruff format", [str(TOOLS / "ruff"), "format", "--check", *PY_TARGETS], BACKEND)
    step("mypy", [str(TOOLS / "mypy")], BACKEND)

    step(
        "secret scan",
        [str(VENV_PYTHON), str(ROOT / "scripts" / "security_scan.py"), "--secrets"],
        ROOT,
    )

    ok, message = check_groq_imports()
    print(
        f"\n=== groq import rule ===\n{message}\n--- groq import rule: {'PASS' if ok else 'FAIL'}"
    )
    results.append(("groq import rule", ok))

    mongo = None
    try:
        print("\n=== private MongoDB for tests ===", flush=True)
        mongo = mongo_local.start()
        print("started" if mongo.started_here else "already running")
        step("pytest", [str(VENV_PYTHON), "-m", "pytest", "-q"], BACKEND)
    except mongo_local.MongoLocalError as exc:
        print(f"ERROR: {exc}")
        results.append(("pytest", False))
    finally:
        if mongo is not None and mongo.started_here:
            mongo_local.stop(handle=mongo)
            print("Private MongoDB stopped (it was started for the tests).")

    step("eslint", [node_tool("eslint"), "."], FRONTEND)
    step("prettier", [node_tool("prettier"), "--check", "."], FRONTEND)
    step("vitest", [node_tool("vitest"), "run"], FRONTEND)
    step("vite build", [node_tool("vite"), "build"], FRONTEND)
    if "--skip-quality" not in sys.argv:
        step(
            "quality vs baseline",
            [str(VENV_PYTHON), str(ROOT / "eval" / "check_quality.py")],
            BACKEND,
        )
    if "--skip-e2e" not in sys.argv:
        step("playwright e2e", [str(VENV_PYTHON), str(ROOT / "scripts" / "e2e.py")], ROOT)

    print("\n=== Summary ===")
    for name, passed in results:
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    failed = [name for name, passed in results if not passed]
    print("\nAll checks passed." if not failed else f"\n{len(failed)} check(s) failed.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
