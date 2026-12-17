"""Connection checks. They read only: no document, index or collection is changed."""

from __future__ import annotations

import time
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from qdrant_client import AsyncQdrantClient

from app.db.mongo import Document

TRANSACTION_FIX = (
    "MongoDB is not running as a replica set, so transactions are unavailable. "
    "Start the app with `python scripts/dev.py`, which runs this app's private MongoDB "
    "as replica set rs0, or point MONGODB_URI at a replica-set member."
)


async def check_mongo(client: AsyncMongoClient[Document], db_name: str) -> dict[str, Any]:
    started = time.perf_counter()
    result: dict[str, Any] = {"ok": False, "database": db_name, "transactions": False}
    try:
        hello = await client.admin.command("hello")
        result["replica_set"] = hello.get("setName")
        result["version"] = (await client.server_info()).get("version")
        if not hello.get("setName") or not hello.get("isWritablePrimary"):
            result["error"] = TRANSACTION_FIX
            return result
        # Prove transactions work with a read-only transaction that is then aborted.
        async with client.start_session() as session:
            await session.start_transaction()
            try:
                await client[db_name]["jobs"].find_one({}, {"_id": 1}, session=session)
            finally:
                await session.abort_transaction()
        result["transactions"] = True
        result["ok"] = True
    except PyMongoError as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result


async def check_qdrant(client: AsyncQdrantClient, collections: list[str]) -> dict[str, Any]:
    started = time.perf_counter()
    result: dict[str, Any] = {"ok": False, "collections": {}}
    try:
        info = await client.info()
        result["version"] = info.version
        missing = []
        for name in collections:
            exists = await client.collection_exists(name)
            result["collections"][name] = "present" if exists else "missing"
            if not exists:
                missing.append(name)
        if missing:
            result["error"] = (
                f"Missing collections: {', '.join(missing)}. "
                "Run `python -m app.cli init` from backend/."
            )
        else:
            result["ok"] = True
    except Exception as exc:  # qdrant-client raises several transport-specific types
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result
