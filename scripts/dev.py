"""Start everything for local development with one command:

    python scripts/dev.py

Starts this app's private MongoDB (if not running), the backend API on 127.0.0.1:8000,
the worker, and the frontend on http://localhost:5173. Press Ctrl+C to stop them all.
Child processes are stopped by their own process IDs only.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WINDOWS = sys.platform == "win32"
VENV_PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")

sys.path.insert(0, str(Path(__file__).resolve().parent))

COLORS = {"api": "\033[36m", "worker": "\033[35m", "web": "\033[32m", "dev": "\033[33m"}
RESET = "\033[0m"
_print_lock = threading.Lock()


def say(name: str, line: str) -> None:
    with _print_lock:
        print(f"{COLORS.get(name, '')}[{name:>6}]{RESET} {line}", flush=True)


@dataclass
class Child:
    name: str
    args: list[str]
    cwd: Path
    process: subprocess.Popen[bytes] | None = field(default=None)

    def start(self) -> None:
        kwargs: dict[str, object] = {
            "cwd": self.cwd,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "env": {**os.environ, "PYTHONUNBUFFERED": "1", "FORCE_COLOR": "1"},
        }
        if IS_WINDOWS:
            # Own process group: Ctrl+C in this console reaches only dev.py, which then
            # stops each child in order.
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        self.process = subprocess.Popen(self.args, **kwargs)  # type: ignore[call-overload]  # noqa: S603
        threading.Thread(target=self._pump, args=(self.process.stdout,), daemon=True).start()

    def _pump(self, stream: IO[bytes] | None) -> None:
        if stream is None:
            return
        for raw in iter(stream.readline, b""):
            say(self.name, raw.decode("utf-8", errors="replace").rstrip())

    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def request_stop(self) -> None:
        if not self.running():
            return
        assert self.process is not None
        try:
            if IS_WINDOWS:
                os.kill(self.process.pid, signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(self.process.pid, signal.SIGTERM)
        except OSError:
            pass

    def wait_or_kill(self, timeout: float) -> None:
        if self.process is None:
            return
        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            say("dev", f"{self.name} did not stop in {timeout:.0f}s; force-stopping it")
            if IS_WINDOWS:
                subprocess.run(  # noqa: S603
                    ["taskkill", "/T", "/F", "/PID", str(self.process.pid)],  # noqa: S607
                    capture_output=True,
                    check=False,
                )
            else:
                os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(timeout=10)


def preflight() -> list[str]:
    problems = []
    if not VENV_PYTHON.exists():
        problems.append("Python virtual env missing. See README: 'Set up the backend'.")
    if not (FRONTEND / "node_modules" / "vite").exists():
        problems.append("Frontend packages missing. Run: cd frontend && npm install")
    if not (ROOT / ".env").exists():
        problems.append("No .env file. Copy .env.example to .env and fill in the values.")
    return problems


def wait_for_ready(url: str, timeout: float) -> dict[str, object] | None:
    deadline = time.monotonic() + timeout
    last: dict[str, object] | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
                return json.loads(resp.read())  # type: ignore[no-any-return]
        except urllib.error.HTTPError as exc:  # 503 still has a useful body
            last = json.loads(exc.read() or b"{}")
            if exc.code == 503:
                return last
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(1)
    return last


def in_venv() -> bool:
    return Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()


def relaunch_in_venv() -> int:
    """Run this script again with the project's virtual-env Python."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # the child handles Ctrl+C and cleans up
    return subprocess.call([str(VENV_PYTHON), __file__, *sys.argv[1:]])  # noqa: S603


def main() -> int:
    # Child output may contain characters the console cannot show; never crash on them.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if not in_venv():
        if not VENV_PYTHON.exists():
            say("dev", "ERROR: Python virtual env missing. See README: 'Set up the backend'.")
            return 1
        return relaunch_in_venv()
    if not IS_WINDOWS:
        os.environ.setdefault("TERM", "xterm")
    elif hasattr(os, "system"):
        os.system("")  # noqa: S605,S607  # enables ANSI colours in the Windows console

    problems = preflight()
    if problems:
        for p in problems:
            say("dev", f"ERROR: {p}")
        return 1

    import mongo_local

    from app.config import get_settings

    settings = get_settings()
    say("dev", f"Starting private MongoDB on 127.0.0.1:{settings.mongod_port} ...")
    try:
        mongo = mongo_local.start(settings)
    except mongo_local.MongoLocalError as exc:
        say("dev", f"ERROR: {exc}")
        return 1
    say("dev", "MongoDB " + ("started" if mongo.started_here else "already running") + ".")

    py = str(VENV_PYTHON)
    children = [
        Child(
            "api",
            [
                py,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                settings.api_host,
                "--port",
                str(settings.api_port),
                "--no-access-log",
            ],
            BACKEND,
        ),
        Child("worker", [py, "worker.py"], BACKEND),
        Child("web", ["node", str(FRONTEND / "node_modules/vite/bin/vite.js")], FRONTEND),
    ]

    stop_requested = threading.Event()

    def on_signal(*_: object) -> None:
        stop_requested.set()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    if IS_WINDOWS:
        signal.signal(signal.SIGBREAK, on_signal)

    exit_code = 0
    try:
        for child in children:
            child.start()
        api_url = f"http://{settings.api_host}:{settings.api_port}/health/ready"
        ready = wait_for_ready(api_url, timeout=60)
        if ready is None:
            say("dev", "WARNING: backend did not answer /health/ready within 60s.")
        else:
            checks = ready.get("checks", {})
            assert isinstance(checks, dict)
            mongo_ok = checks.get("mongodb", {}).get("ok")
            qdrant_ok = checks.get("qdrant", {}).get("ok")
            say("dev", f"Readiness: {ready.get('status')} (mongodb={mongo_ok}, qdrant={qdrant_ok})")
        say("dev", "App: http://localhost:5173   API: http://127.0.0.1:8000/docs")
        say("dev", "Press Ctrl+C to stop everything.")

        while not stop_requested.is_set():
            for child in children:
                if not child.running():
                    code = child.process.returncode if child.process else "?"
                    say("dev", f"{child.name} exited (code {code}); stopping everything.")
                    exit_code = 1
                    stop_requested.set()
                    break
            stop_requested.wait(0.5)
    finally:
        say("dev", "Stopping ...")
        for child in reversed(children):
            child.request_stop()
        for child in reversed(children):
            child.wait_or_kill(timeout=10)
            say("dev", f"{child.name} stopped.")
        if mongo.started_here:
            try:
                mongo_local.stop(settings, mongo)
                say("dev", "Private MongoDB stopped.")
            except mongo_local.MongoLocalError as exc:
                say("dev", f"ERROR stopping MongoDB: {exc}")
        else:
            say("dev", "Private MongoDB was already running before; left running.")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
