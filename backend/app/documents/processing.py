"""The `document.process` job: extract, chunk, store chunks in MongoDB, index them in
Qdrant, then mark the document ready (and current) with an audit event.

Every step can safely run again after a crash: chunks are replaced in one transaction,
Qdrant points have fixed IDs, and stale points from a longer earlier run are deleted.
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.db.mongo import Document
from app.documents.chunker import Chunk, chunk_blocks
from app.documents.extract_docx import extract_docx
from app.documents.extract_pdf import extract_pdf
from app.documents.model import Extraction, ExtractionError
from app.jobs.queue import Job
from app.jobs.runner import JobContext, PermanentJobError
from app.resources import Resources
from app.search.index import (
    chunk_point_id,
    delete_document_points,
    set_document_current,
    upsert_points,
)

WORKER_ACTOR = Actor.system("worker")
EMBED_BATCH = 32


def extract(path: Path, kind: str) -> Extraction:
    if kind == "pdf":
        return extract_pdf(path)
    if kind == "docx":
        return extract_docx(path)
    raise ExtractionError(f"Unsupported file kind {kind!r}")


def chunk_id(document_id: str, position: int) -> str:
    return f"{document_id}:{position:05d}"


def chunk_record(doc: Document, chunk: Chunk) -> Document:
    document_id = str(doc["_id"])
    return {
        "_id": chunk_id(document_id, chunk.position),
        "document_id": document_id,
        "product_id": doc["product_id"],
        "title": doc["title"],
        "doc_type": doc["doc_type"],
        "version": doc["version"],
        "position": chunk.position,
        "kind": chunk.kind,
        "section_path": chunk.section_path,
        "heading": chunk.heading,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "text": chunk.text,
        "token_count": chunk.token_count,
        "text_hash": hashlib.sha256(chunk.text.encode("utf-8")).hexdigest(),
    }


def point_payload(record: Document) -> dict[str, Any]:
    return {
        "chunk_id": record["_id"],
        "document_id": record["document_id"],
        "product_id": record["product_id"],
        "doc_type": record["doc_type"],
        "version": record["version"],
        "position": record["position"],
        "kind": record["kind"],
        "page_start": record["page_start"],
        "page_end": record["page_end"],
        "is_current": False,  # switched on when the document is marked current
    }


async def index_records(
    ctx_progress: Any,
    res: Resources,
    embedder: Any,
    collection: str,
    doc: Document,
    records: list[Document],
) -> None:
    title = doc["title"]
    total = len(records)
    for start in range(0, total, EMBED_BATCH):
        batch = records[start : start + EMBED_BATCH]
        texts = [
            Chunk(
                position=r["position"],
                text=r["text"],
                section_path=r["section_path"],
                page_start=r["page_start"],
                page_end=r["page_end"],
                kind=r["kind"],
                token_count=r["token_count"],
            ).embedding_text(title)
            for r in batch
        ]
        dense = await asyncio.to_thread(embedder.embed_dense, texts)
        sparse = await asyncio.to_thread(embedder.embed_sparse, texts)
        await upsert_points(
            res.qdrant,
            collection,
            [chunk_point_id(r["document_id"], r["position"]) for r in batch],
            dense,
            sparse,
            [point_payload(r) for r in batch],
        )
        if ctx_progress is not None:
            await ctx_progress("indexing", min(start + EMBED_BATCH, total), total)
    await delete_document_points(res.qdrant, collection, str(doc["_id"]), min_position=total)


class DocumentProcessHandler:
    async def run(self, ctx: JobContext) -> dict[str, Any]:
        res = ctx.res
        document_id = ctx.job.payload["document_id"]
        oid = ObjectId(document_id)
        doc = await res.db["documents"].find_one({"_id": oid})
        if doc is None:
            raise PermanentJobError(f"Document {document_id} no longer exists.")
        await res.db["documents"].update_one(
            {"_id": oid}, {"$set": {"status": "processing", "error": None}}
        )

        await ctx.progress("extracting")
        path = res.settings.upload_dir / doc["storage_name"]
        if not path.exists():
            raise PermanentJobError(f"The stored file {doc['storage_name']} is missing.")
        try:
            extraction = await asyncio.to_thread(extract, path, doc["file_kind"])
        except ExtractionError as exc:
            raise PermanentJobError(str(exc)) from exc

        await ctx.progress("chunking", 0, extraction.page_count)
        chunks = chunk_blocks(
            extraction.blocks,
            target=res.settings.chunk_target_tokens,
            overlap=res.settings.chunk_overlap_tokens,
            max_table=res.settings.chunk_max_table_tokens,
        )
        if not chunks:
            raise PermanentJobError("No text was found to index.")
        records = [chunk_record(doc, c) for c in chunks]

        async def replace_chunks(session: AsyncClientSession) -> None:
            await res.db["chunks"].delete_many({"document_id": document_id}, session=session)
            await res.db["chunks"].insert_many(records, session=session)

        async with res.mongo.start_session() as session:
            await session.with_transaction(replace_chunks)  # chunks are not audited data

        await ctx.progress("indexing", 0, len(records))
        collection = res.settings.qdrant_chunks_collection
        await index_records(ctx.progress, res, ctx.embedder, collection, doc, records)

        await ctx.progress("finalizing", len(records), len(records))
        is_current, superseded = await finalize_document(res, doc, extraction, len(records))
        await set_document_current(res.qdrant, collection, document_id, is_current)
        for old_id in superseded:
            await set_document_current(res.qdrant, collection, old_id, False)
        return {
            "chunks": len(records),
            "pages": extraction.page_count,
            "pages_without_text": extraction.pages_without_text,
            "is_current": is_current,
            "superseded": superseded,
        }

    async def on_failed(self, res: Resources, job: Job, error: str) -> None:
        document_id = job.payload.get("document_id")
        if not document_id:
            return
        oid = ObjectId(document_id)

        async def work(session: AsyncClientSession) -> None:
            doc = await res.db["documents"].find_one({"_id": oid}, session=session)
            if doc is None:
                return
            await res.db["documents"].update_one(
                {"_id": oid}, {"$set": {"status": "failed", "error": error}}, session=session
            )
            await record_event(
                res.db,
                session,
                actor=WORKER_ACTOR,
                action="document.failed",
                entity_type="document",
                entity_id=document_id,
                old={"status": doc["status"]},
                new={"status": "failed", "error": error},
            )

        await audited_transaction(res.mongo, work)


async def finalize_document(
    res: Resources, doc: Document, extraction: Extraction, chunk_count: int
) -> tuple[bool, list[str]]:
    """Mark the document ready, and current unless a newer ready version exists. Returns
    whether it is current, and the IDs of the versions it supersedes."""
    document_id = str(doc["_id"])

    async def work(session: AsyncClientSession) -> tuple[bool, list[str]]:
        current = await res.db["documents"].find_one({"_id": doc["_id"]}, session=session)
        if current is None:
            raise PermanentJobError(f"Document {document_id} no longer exists.")
        newer = await res.db["documents"].find_one(
            {
                "product_id": doc["product_id"],
                "title_key": doc["title_key"],
                "status": "ready",
                "version": {"$gt": doc["version"]},
            },
            session=session,
        )
        make_current = newer is None
        update = {
            "status": "ready",
            "error": None,
            "warnings": extraction.warnings,
            "page_count": extraction.page_count,
            "pages_without_text": extraction.pages_without_text,
            "page_numbers_estimated": extraction.page_numbers_estimated,
            "chunk_count": chunk_count,
            "processed_at": utc_now_ms(),
            "is_current": make_current,
        }
        if newer is not None:
            update["superseded_by"] = str(newer["_id"])
        await res.db["documents"].update_one({"_id": doc["_id"]}, {"$set": update}, session=session)
        await record_event(
            res.db,
            session,
            actor=WORKER_ACTOR,
            action="document.processed",
            entity_type="document",
            entity_id=document_id,
            old={"status": current["status"], "is_current": current.get("is_current", False)},
            new={
                "status": "ready",
                "is_current": make_current,
                "chunk_count": chunk_count,
                "page_count": extraction.page_count,
                "pages_without_text": extraction.pages_without_text,
            },
        )
        superseded: list[str] = []
        if make_current:
            older = res.db["documents"].find(
                {
                    "product_id": doc["product_id"],
                    "title_key": doc["title_key"],
                    "is_current": True,
                    "_id": {"$ne": doc["_id"]},
                },
                session=session,
            )
            async for old in older:
                await res.db["documents"].update_one(
                    {"_id": old["_id"]},
                    {"$set": {"is_current": False, "superseded_by": document_id}},
                    session=session,
                )
                await record_event(
                    res.db,
                    session,
                    actor=WORKER_ACTOR,
                    action="document.superseded",
                    entity_type="document",
                    entity_id=str(old["_id"]),
                    old={"is_current": True},
                    new={"is_current": False, "superseded_by": document_id},
                    reason=f"Version {doc['version']} is now current.",
                )
                superseded.append(str(old["_id"]))
        return make_current, superseded

    return await audited_transaction(res.mongo, work)
