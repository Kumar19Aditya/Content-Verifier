"""Background worker process.

Phase 1 scope: start, confirm the databases are reachable, report a heartbeat, and stop
cleanly on Ctrl+C, SIGTERM or (on Windows) CTRL_BREAK. The job queue arrives in Phase 3.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys

from app.config import get_settings
from app.db.checks import check_mongo, check_qdrant
from app.logging_setup import configure_logging
from app.resources import open_resources

logger = logging.getLogger("app.worker")
HEARTBEAT_SECONDS = 60


def _install_stop_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()

    def request_stop(*_: object) -> None:
        loop.call_soon_threadsafe(stop.set)

    signals = [signal.SIGINT, signal.SIGTERM]
    if sys.platform == "win32":
        signals.append(signal.SIGBREAK)
    for sig in signals:
        signal.signal(sig, request_stop)


async def run() -> int:
    settings = get_settings()
    stop = asyncio.Event()
    _install_stop_handlers(stop)
    res = open_resources(settings)
    try:
        mongo = await check_mongo(res.mongo, settings.mongodb_db)
        qdrant = await check_qdrant(res.qdrant, res.qdrant_collections)
        logger.info(
            "worker_started",
            extra={"mongodb_ok": mongo["ok"], "qdrant_ok": qdrant["ok"]},
        )
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=HEARTBEAT_SECONDS)
            except TimeoutError:
                logger.info("worker_heartbeat")
    finally:
        await res.close()
        logger.info("worker_stopped")
    return 0


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, process="worker")
    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
