"""Background worker process: runs queued jobs one at a time.

Stops cleanly on Ctrl+C, SIGTERM or (on Windows) CTRL_BREAK: a job in progress is handed
back to the queue without using up an attempt. If the process is killed outright, the job's
lease runs out and the next worker picks it up again.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import socket
import sys
import time
import uuid

from app.config import Settings, get_settings
from app.db.checks import check_mongo, check_qdrant
from app.jobs.handlers import build_handlers, make_queue
from app.jobs.runner import JobRunner
from app.logging_setup import configure_logging
from app.resources import open_resources, try_initialize_storage
from app.search.embeddings import get_embedder

logger = logging.getLogger("app.worker")
IDLE_LOG_SECONDS = 300


def _install_stop_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()

    def request_stop(*_: object) -> None:
        loop.call_soon_threadsafe(stop.set)

    signals = [signal.SIGINT, signal.SIGTERM]
    if sys.platform == "win32":
        signals.append(signal.SIGBREAK)
    for sig in signals:
        signal.signal(sig, request_stop)


async def run(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    stop = asyncio.Event()
    _install_stop_handlers(stop)
    res = open_resources(settings)
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
    try:
        await try_initialize_storage(res)
        mongo = await check_mongo(res.mongo, settings.mongodb_db)
        qdrant = await check_qdrant(res.qdrant, res.qdrant_collections)
        runner = JobRunner(
            res=res,
            queue=make_queue(res),
            handlers=build_handlers(),
            embedder=get_embedder(settings),
            worker_id=worker_id,
            heartbeat_seconds=max(settings.job_lease_seconds / 3, 0.5),
        )
        logger.info(
            "worker_started",
            extra={
                "worker_id": worker_id,
                "mongodb_ok": mongo["ok"],
                "qdrant_ok": qdrant["ok"],
                "embedder": settings.embedder,
            },
        )
        last_log = time.monotonic()
        while not stop.is_set():
            task = asyncio.create_task(runner.run_once())
            stopper = asyncio.create_task(stop.wait())
            done, _ = await asyncio.wait({task, stopper}, return_when=asyncio.FIRST_COMPLETED)
            if task not in done:
                task.cancel()  # the runner hands the job back to the queue
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                break
            stopper.cancel()
            try:
                worked = task.result()
            except Exception:
                logger.exception("worker_loop_error")
                worked = False
            if not worked:
                if time.monotonic() - last_log > IDLE_LOG_SECONDS:
                    logger.info("worker_idle")
                    last_log = time.monotonic()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=settings.job_poll_seconds)
    finally:
        await res.close()
        logger.info("worker_stopped", extra={"worker_id": worker_id})
    return 0


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, process="worker")
    return asyncio.run(run(settings))


if __name__ == "__main__":
    sys.exit(main())
