"""End-to-end browser test of the full journey: letter upload -> split -> assign -> draft ->
submit -> approve and sign -> export, then audit verification.

    python scripts/e2e.py

Starts an isolated copy of the app on 127.0.0.1:8100 (API) and localhost:5180 (web) with a
throwaway database `ha_copilot_e2e_<random>` and Qdrant prefix of the same name, the fake
embedder, and the offline LLM stand-in (LLM_MODE=fake: no Groq calls). Everything it created
is deleted at the end.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WINDOWS = sys.platform == "win32"
VENV_PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
API_PORT, WEB_PORT = 8100, 5180


def main() -> int:
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        return subprocess.call([str(VENV_PYTHON), __file__])
    sys.path.insert(0, str(BACKEND))
    sys.path.insert(0, str(ROOT / "scripts"))
    import mongo_local

    run = uuid.uuid4().hex[:8]
    temp = ROOT / "data" / f"e2e_{run}"
    temp.mkdir(parents=True)
    env = {
        **os.environ,
        "MONGODB_DB": f"ha_copilot_e2e_{run}",
        "QDRANT_PREFIX": f"ha_copilot_e2e_{run}_",
        "EMBEDDER": "fake",
        "LLM_MODE": "fake",
        "UPLOAD_DIR": str(temp / "uploads"),
        "DEMO_CREDENTIALS_FILE": str(temp / "users.txt"),
        "ALLOWED_ORIGINS": json.dumps(
            [f"http://localhost:{WEB_PORT}", f"http://127.0.0.1:{WEB_PORT}"]
        ),
        "JOB_POLL_SECONDS": "0.3",
        "LOG_LEVEL": "WARNING",
        "PYTHONUNBUFFERED": "1",
    }
    mongo = mongo_local.start()
    procs: list[subprocess.Popen[bytes]] = []
    log = None
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0
    code = 1
    try:
        py = str(VENV_PYTHON)
        for command in (["seed-demo-users"], ["upload-dossier"]):
            subprocess.run(
                [py, "-m", "app.cli", *command],
                cwd=BACKEND,
                env=env,
                check=True,
                stdout=subprocess.DEVNULL,
            )
        users = {}
        names = {
            "coordinator": "Casey Coordinator",
            "expert": "Erin Expert",
            "approver": "Avery Approver",
            "admin": "Alex Admin",
        }
        for line in (temp / "users.txt").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 3 and "@" in parts[1]:
                users[parts[0]] = {"email": parts[1], "password": parts[2], "name": names[parts[0]]}
        log = (temp / "servers.log").open("wb")
        procs.append(
            subprocess.Popen(
                [
                    py,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(API_PORT),
                ],
                cwd=BACKEND,
                env=env,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
        )
        procs.append(
            subprocess.Popen(
                [py, "worker.py"],
                cwd=BACKEND,
                env=env,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
        )
        procs.append(
            subprocess.Popen(
                ["node", str(FRONTEND / "node_modules/vite/bin/vite.js"), "--bypass-lock"],
                cwd=FRONTEND,
                env={
                    **env,
                    "VITE_PORT": str(WEB_PORT),
                    "VITE_API_TARGET": f"http://127.0.0.1:{API_PORT}",
                },
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
        )
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://localhost:{WEB_PORT}/health/ready", timeout=3
                ) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            print("The e2e app did not become ready; see", temp / "servers.log")
            return 1
        print(f"e2e app ready (db {env['MONGODB_DB']}); running Playwright ...", flush=True)
        npx = "npx.cmd" if IS_WINDOWS else "npx"
        code = subprocess.call(
            [npx, "playwright", "test"],
            cwd=FRONTEND,
            env={
                **env,
                "E2E_BASE_URL": f"http://localhost:{WEB_PORT}",
                "E2E_USERS": json.dumps(users),
            },
        )
    finally:
        for proc in procs:
            if proc.poll() is None:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)]
                    if IS_WINDOWS
                    else ["kill", str(proc.pid)],
                    capture_output=True,
                    check=False,
                )
        for proc in procs:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        if log is not None:
            log.close()  # Windows cannot delete an open file
        _cleanup(env, keep_files=code != 0)
        if mongo.started_here:
            mongo_local.stop(handle=mongo)
    print("E2E PASSED" if code == 0 else "E2E FAILED")
    return code


def _cleanup(env: dict[str, str], keep_files: bool) -> None:
    """Drop only what this run created: its database and its prefixed collections."""
    import shutil

    from pymongo import MongoClient
    from qdrant_client import QdrantClient

    from app.config import get_settings

    db, prefix = env["MONGODB_DB"], env["QDRANT_PREFIX"]
    assert db.startswith("ha_copilot_e2e_") and prefix.startswith("ha_copilot_e2e_")
    settings = get_settings()
    MongoClient(settings.mongodb_uri).drop_database(db)
    qdrant = QdrantClient(url=settings.qdrant_url)
    for c in qdrant.get_collections().collections:
        if c.name.startswith(prefix):
            qdrant.delete_collection(c.name)
    if not keep_files:  # keep servers.log after a failure
        shutil.rmtree(Path(env["UPLOAD_DIR"]).parent, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
