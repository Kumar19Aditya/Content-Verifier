"""Command line tools. Run from `backend/`:

python -m app.cli check   # read-only connection check (MongoDB transactions, Qdrant)
python -m app.cli init    # create this app's indexes and Qdrant collections if missing
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from app.config import get_settings
from app.db.checks import check_mongo, check_qdrant
from app.logging_setup import configure_logging
from app.resources import initialize_storage, open_resources


async def _check() -> int:
    settings = get_settings()
    res = open_resources(settings)
    try:
        mongo = await check_mongo(res.mongo, settings.mongodb_db)
        qdrant = await check_qdrant(res.qdrant, res.qdrant_collections)
    finally:
        await res.close()
    print(json.dumps({"mongodb": mongo, "qdrant": qdrant}, indent=2))
    if not mongo["transactions"]:
        print(f"\nSTOP: {mongo.get('error', 'MongoDB transactions unavailable.')}")
        return 2
    if not qdrant["ok"]:
        print(f"\nQdrant not ready: {qdrant.get('error')}")
        return 1
    print("\nOK: MongoDB supports transactions and Qdrant is reachable.")
    return 0


async def _init() -> int:
    settings = get_settings()
    res = open_resources(settings)
    try:
        mongo = await check_mongo(res.mongo, settings.mongodb_db)
        if not mongo["transactions"]:
            print(f"STOP: {mongo.get('error')}")
            return 2
        statuses = await initialize_storage(res)
    finally:
        await res.close()
    print(json.dumps({"mongodb_db": settings.mongodb_db, "qdrant": statuses}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Read-only connection check")
    sub.add_parser("init", help="Create this app's indexes and Qdrant collections")
    args = parser.parse_args(argv)
    configure_logging("WARNING", process="cli")
    if args.command == "check":
        return asyncio.run(_check())
    return asyncio.run(_init())


if __name__ == "__main__":
    sys.exit(main())
