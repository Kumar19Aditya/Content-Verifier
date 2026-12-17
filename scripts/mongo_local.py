"""This app's private MongoDB: a second `mongod` from the installed MongoDB, run as the
one-node replica set `rs0` on 127.0.0.1:27018 with its data in `data/mongo/`.

Your existing MongoDB service is never touched. This script stops a mongod only after
confirming that its data folder is this project's `data/mongo/db`.

    python scripts/mongo_local.py start    # start in the background (if not running)
    python scripts/mongo_local.py status
    python scripts/mongo_local.py stop
"""

from __future__ import annotations

import glob
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pymongo import MongoClient  # noqa: E402
from pymongo.errors import ConnectionFailure, OperationFailure, PyMongoError  # noqa: E402

from app.config import Settings, get_settings  # noqa: E402

NOT_YET_INITIALIZED = 94


class MongoLocalError(RuntimeError):
    pass


@dataclass
class MongoHandle:
    pid: int
    started_here: bool
    process: subprocess.Popen[bytes] | None


def _db_dir(settings: Settings) -> Path:
    return Path(settings.mongod_data_dir) / "db"


def find_mongod(settings: Settings) -> str:
    if settings.mongod_path:
        if not Path(settings.mongod_path).is_file():
            raise MongoLocalError(f"MONGOD_PATH does not exist: {settings.mongod_path}")
        return settings.mongod_path
    if sys.platform == "win32":
        pattern = r"C:\Program Files\MongoDB\Server\*\bin\mongod.exe"
        found = sorted(glob.glob(pattern), key=_version_key, reverse=True)
        if found:
            return found[0]
    else:
        for candidate in ("/usr/bin/mongod", "/usr/local/bin/mongod", "/opt/homebrew/bin/mongod"):
            if Path(candidate).is_file():
                return candidate
    raise MongoLocalError("Could not find mongod. Set MONGOD_PATH in .env to its full path.")


def _version_key(path: str) -> tuple[int, ...]:
    version = Path(path).parents[1].name
    return tuple(int(p) if p.isdigit() else 0 for p in version.split("."))


def _client(settings: Settings, timeout_ms: int = 1500) -> MongoClient[dict[str, object]]:
    return MongoClient(
        "127.0.0.1",
        settings.mongod_port,
        directConnection=True,
        serverSelectionTimeoutMS=timeout_ms,
        connectTimeoutMS=timeout_ms,
    )


def _same_path(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def probe(settings: Settings) -> dict[str, object] | None:
    """Return info about whatever mongod listens on the private port, or None."""
    client = _client(settings)
    try:
        opts = client.admin.command("getCmdLineOpts")
        status = client.admin.command("serverStatus")
        hello = client.admin.command("hello")
    except PyMongoError:
        return None
    finally:
        client.close()
    db_path = opts.get("parsed", {}).get("storage", {}).get("dbPath", "")
    return {
        "pid": int(status.get("pid", 0)),
        "db_path": db_path,
        "ours": _same_path(db_path, _db_dir(settings)),
        "set_name": hello.get("setName"),
        "primary": bool(hello.get("isWritablePrimary")),
    }


def _initiate_and_wait(settings: Settings, timeout: float = 30) -> None:
    client = _client(settings, timeout_ms=5000)
    try:
        try:
            client.admin.command("replSetGetStatus")
        except OperationFailure as exc:
            if exc.code != NOT_YET_INITIALIZED:
                raise
            client.admin.command(
                "replSetInitiate",
                {
                    "_id": settings.mongod_replset,
                    "members": [{"_id": 0, "host": f"127.0.0.1:{settings.mongod_port}"}],
                },
            )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if client.admin.command("hello").get("isWritablePrimary"):
                return
            time.sleep(0.5)
    finally:
        client.close()
    raise MongoLocalError("Private MongoDB did not become primary in time.")


def start(settings: Settings | None = None, detached: bool = False) -> MongoHandle:
    settings = settings or get_settings()
    existing = probe(settings)
    if existing is not None:
        if not existing["ours"]:
            raise MongoLocalError(
                f"Port {settings.mongod_port} is used by another MongoDB "
                f"(data folder {existing['db_path']}). Set MONGOD_PORT to a free port."
            )
        _initiate_and_wait(settings)
        return MongoHandle(pid=int(str(existing["pid"])), started_here=False, process=None)

    mongod = find_mongod(settings)
    db_dir = _db_dir(settings)
    db_dir.mkdir(parents=True, exist_ok=True)
    log_path = Path(settings.mongod_data_dir) / "mongod.log"
    args = [
        mongod,
        "--replSet",
        settings.mongod_replset,
        "--port",
        str(settings.mongod_port),
        "--bind_ip",
        "127.0.0.1",
        "--dbpath",
        str(db_dir),
        "--logpath",
        str(log_path),
        "--logappend",
    ]
    kwargs: dict[str, object] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP
        if detached:
            flags |= subprocess.DETACHED_PROCESS
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(args, **kwargs)  # type: ignore[call-overload]  # noqa: S603

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise MongoLocalError(f"mongod exited with code {process.returncode}. See {log_path}.")
        if probe(settings) is not None:
            break
        time.sleep(0.5)
    else:
        process.kill()
        raise MongoLocalError(f"mongod did not start within 30 seconds. See {log_path}.")
    _initiate_and_wait(settings)
    return MongoHandle(pid=process.pid, started_here=True, process=process)


def stop(settings: Settings | None = None, handle: MongoHandle | None = None) -> bool:
    """Cleanly shut down this app's private mongod. Returns True if one was stopped."""
    settings = settings or get_settings()
    info = probe(settings)
    if info is None:
        return False
    if not info["ours"]:
        raise MongoLocalError(
            f"Refusing to stop MongoDB on port {settings.mongod_port}: its data folder "
            f"{info['db_path']} is not this project's."
        )
    client = _client(settings, timeout_ms=3000)
    try:
        client.admin.command("shutdown")
    except (ConnectionFailure, OperationFailure):
        pass  # the server closes the connection while shutting down
    finally:
        client.close()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if probe(settings) is None:
            break
        time.sleep(0.5)
    if handle and handle.process is not None:
        try:
            handle.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            handle.process.kill()  # this exact process only, never by name
    return True


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "status"
    settings = get_settings()
    try:
        if command == "start":
            handle = start(settings, detached=True)
            state = "started" if handle.started_here else "already running"
            print(f"Private MongoDB {state} on 127.0.0.1:{settings.mongod_port} (pid {handle.pid})")
        elif command == "stop":
            stopped = stop(settings)
            print("Private MongoDB stopped." if stopped else "Private MongoDB was not running.")
        elif command == "status":
            info = probe(settings)
            if info is None:
                print(f"Private MongoDB is not running on port {settings.mongod_port}.")
            else:
                print(
                    f"Running: pid={info['pid']} replica_set={info['set_name']} "
                    f"primary={info['primary']} ours={info['ours']}"
                )
        else:
            print(__doc__)
            return 2
    except MongoLocalError as exc:
        print(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
