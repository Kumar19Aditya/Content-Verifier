"""Shared connections for the API and the worker."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from qdrant_client import AsyncQdrantClient

from app.config import Settings
from app.db.indexes import ensure_indexes
from app.db.mongo import Document, create_mongo_client, get_database
from app.db.qdrant import CollectionSpec, create_qdrant_client, ensure_collection

logger = logging.getLogger(__name__)


@dataclass
class Resources:
    settings: Settings
    mongo: AsyncMongoClient[Document]
    db: AsyncDatabase[Document]
    qdrant: AsyncQdrantClient

    @property
    def qdrant_collections(self) -> list[str]:
        return [
            self.settings.qdrant_chunks_collection,
            self.settings.qdrant_precedents_collection,
        ]

    async def close(self) -> None:
        await self.mongo.close()
        await self.qdrant.close()


def open_resources(settings: Settings) -> Resources:
    mongo = create_mongo_client(settings.mongodb_uri)
    api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    return Resources(
        settings=settings,
        mongo=mongo,
        db=get_database(mongo, settings.mongodb_db),
        qdrant=create_qdrant_client(settings.qdrant_url, api_key),
    )


async def initialize_storage(res: Resources) -> dict[str, str]:
    """Create this app's Mongo indexes and Qdrant collections if missing. Idempotent."""
    await ensure_indexes(res.db)
    statuses = {}
    for name in res.qdrant_collections:
        spec = CollectionSpec(name=name, dense_dim=res.settings.dense_dim)
        statuses[name] = await ensure_collection(res.qdrant, spec, res.settings.qdrant_prefix)
    return statuses


async def try_initialize_storage(res: Resources) -> bool:
    """Startup variant: log failures instead of crashing, so /health/ready can report them."""
    try:
        await initialize_storage(res)
        return True
    except Exception as exc:  # Mongo, Qdrant transport, or layout errors
        logger.error(
            "storage_init_failed", extra={"error_type": type(exc).__name__, "error": str(exc)}
        )
        return False
