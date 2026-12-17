"""Rebuild this app's Qdrant collections from MongoDB, the source of truth."""

from __future__ import annotations

import logging

from app.db.mongo import Document
from app.db.qdrant import CollectionSpec, ensure_collection
from app.documents.processing import index_records
from app.precedents import index_precedents
from app.resources import Resources
from app.search.embeddings import Embedder
from app.search.index import set_document_current

logger = logging.getLogger(__name__)


async def rebuild_qdrant(res: Resources, embedder: Embedder) -> dict[str, int]:
    prefix = res.settings.qdrant_prefix
    for name in res.qdrant_collections:
        if not prefix or not name.startswith(prefix):
            raise ValueError(f"Refusing to rebuild {name!r}: outside prefix {prefix!r}")
        if await res.qdrant.collection_exists(name):
            await res.qdrant.delete_collection(name)
        await ensure_collection(
            res.qdrant, CollectionSpec(name=name, dense_dim=res.settings.dense_dim), prefix
        )

    collection = res.settings.qdrant_chunks_collection
    documents = 0
    chunks = 0
    async for doc in res.db["documents"].find({"status": "ready"}).sort("uploaded_at", 1):
        records: list[Document] = (
            await res.db["chunks"]
            .find({"document_id": str(doc["_id"])})
            .sort("position", 1)
            .to_list(length=None)
        )
        if not records:
            continue
        await index_records(None, res, embedder, collection, doc, records)
        await set_document_current(
            res.qdrant, collection, str(doc["_id"]), bool(doc.get("is_current"))
        )
        documents += 1
        chunks += len(records)
        logger.info(
            "rebuilt_document", extra={"document_id": str(doc["_id"]), "chunks": len(records)}
        )
    precedents = await res.db["precedents"].find({}).to_list(length=None)
    await index_precedents(res, embedder, precedents)
    return {"documents": documents, "chunks": chunks, "precedents": len(precedents)}
