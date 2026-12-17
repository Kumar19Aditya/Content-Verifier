"""Past approved answers (precedents): MongoDB `precedents` is the source of truth and the
Qdrant collection `<prefix>precedent_answers` holds approved answers only."""

from __future__ import annotations

import asyncio
from typing import Any

from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.db.mongo import Document
from app.resources import Resources
from app.search.embeddings import Embedder
from app.search.index import point_id, upsert_points


def precedent_point_id(precedent_id: str) -> str:
    return point_id("precedent", precedent_id, 0)


def precedent_text(p: Document) -> str:
    return f"Question ({p['regulator']}): {p['question']}\nApproved answer: {p['answer']}"


async def index_precedents(res: Resources, embedder: Embedder, items: list[Document]) -> None:
    if not items:
        return
    texts = [precedent_text(p) for p in items]
    dense = await asyncio.to_thread(embedder.embed_dense, texts)
    sparse = await asyncio.to_thread(embedder.embed_sparse, texts)
    await upsert_points(
        res.qdrant,
        res.settings.qdrant_precedents_collection,
        [precedent_point_id(str(p["_id"])) for p in items],
        dense,
        sparse,
        [
            {
                "precedent_id": str(p["_id"]),
                "product_id": p["product_id"],
                "country": p.get("country"),
                "topic": p.get("topic"),
            }
            for p in items
        ],
    )


async def import_precedents(
    res: Resources,
    embedder: Embedder,
    product_id: str,
    entries: list[dict[str, Any]],
    actor: Actor,
) -> tuple[int, int]:
    """Insert past answers that are not there yet (by id), audited, then index all given.
    Returns (inserted, indexed)."""
    inserted = 0
    docs: list[Document] = []
    for entry in entries:
        doc: Document = {
            "_id": entry["id"],
            "product_id": product_id,
            "regulator": entry["regulator"],
            "country": entry["country"],
            "answered_on": entry.get("answered_on"),
            "topic": entry.get("topic"),
            "question": entry["question"],
            "answer": entry["answer"],
            "source": "imported",
            "imported_at": utc_now_ms(),
        }
        docs.append(doc)
        if await res.db["precedents"].find_one({"_id": doc["_id"]}):
            continue

        async def work(session: AsyncClientSession, d: Document = doc) -> None:
            await res.db["precedents"].insert_one(d, session=session)
            await record_event(
                res.db,
                session,
                actor=actor,
                action="precedent.import",
                entity_type="precedent",
                entity_id=str(d["_id"]),
                new={k: d[k] for k in ("regulator", "country", "answered_on", "topic")},
            )

        await audited_transaction(res.mongo, work)
        inserted += 1
    stored = (
        await res.db["precedents"].find({"_id": {"$in": [d["_id"] for d in docs]}}).to_list(None)
    )
    await index_precedents(res, embedder, stored)
    return inserted, len(stored)
