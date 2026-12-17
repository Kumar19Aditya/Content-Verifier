"""Document uploads, versions, and reprocessing. Every change is audited in the same
transaction, and the processing job is queued in that transaction too, so an upload never
exists without its job.

Versions: documents with the same product and title (case and spacing ignored) are versions
of one document. A new version becomes current only once it has been indexed; until then the
previous version stays current.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import DuplicateKeyError

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.db.mongo import Document
from app.documents.validation import ValidatedFile, store_file
from app.errors import AppError
from app.jobs.queue import JobQueue, public_job
from app.products import get_product
from app.resources import Resources

DOC_TYPES = ("clinical", "safety", "manufacturing", "labeling", "regulatory", "other")
PROCESS_JOB = "document.process"


def title_key(title: str) -> str:
    return " ".join(title.lower().split())


def parse_document_id(document_id: str) -> ObjectId:
    try:
        return ObjectId(document_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Document not found.") from exc


def to_public(doc: Document, job: Document | None = None) -> dict[str, Any]:
    out = {
        "id": str(doc["_id"]),
        "product_id": doc["product_id"],
        "title": doc["title"],
        "doc_type": doc["doc_type"],
        "version": doc["version"],
        "is_current": doc.get("is_current", False),
        "supersedes": doc.get("supersedes"),
        "superseded_by": doc.get("superseded_by"),
        "filename": doc["filename"],
        "file_kind": doc["file_kind"],
        "size": doc["size"],
        "file_hash": doc["file_hash"],
        "status": doc["status"],
        "error": doc.get("error"),
        "warnings": doc.get("warnings", []),
        "page_count": doc.get("page_count"),
        "pages_without_text": doc.get("pages_without_text", []),
        "page_numbers_estimated": doc.get("page_numbers_estimated", False),
        "chunk_count": doc.get("chunk_count"),
        "uploaded_by": doc.get("uploaded_by"),
        "uploaded_at": doc.get("uploaded_at"),
        "processed_at": doc.get("processed_at"),
        "job_id": doc.get("job_id"),
    }
    if job is not None:
        out["job"] = public_job(job)
    return out


async def upload_document(
    res: Resources,
    queue: JobQueue,
    actor: Actor,
    *,
    product_id: str,
    title: str,
    doc_type: str,
    validated: ValidatedFile,
) -> Document:
    await get_product(res, product_id)
    title = " ".join(title.split())[:300]
    if not title:
        raise AppError(422, "validation_error", "Title is required.")
    if doc_type not in DOC_TYPES:
        raise AppError(
            422, "validation_error", f"Document type must be one of {', '.join(DOC_TYPES)}."
        )

    async def raise_if_duplicate() -> None:
        existing = await res.db["documents"].find_one(
            {"product_id": product_id, "file_hash": validated.sha256}
        )
        if existing is not None:
            raise AppError(
                409,
                "duplicate_document",
                f"This exact file was already uploaded as '{existing['title']}' "
                f"version {existing['version']}.",
                {
                    "document_id": str(existing["_id"]),
                    "title": existing["title"],
                    "version": existing["version"],
                },
            )

    try:
        await raise_if_duplicate()
    except AppError:
        validated.temp_path.unlink(missing_ok=True)
        raise
    stored = store_file(validated, res.settings.upload_dir)
    key = title_key(title)

    async def work(session: AsyncClientSession) -> Document:
        previous = await res.db["documents"].find_one(
            {"product_id": product_id, "title_key": key},
            sort=[("version", -1)],
            session=session,
        )
        doc: Document = {
            "_id": ObjectId(),
            "product_id": product_id,
            "title": title,
            "title_key": key,
            "doc_type": doc_type,
            "version": int(previous["version"]) + 1 if previous else 1,
            "is_current": False,
            "supersedes": str(previous["_id"]) if previous else None,
            "superseded_by": None,
            "filename": validated.original_name,
            "file_kind": validated.kind,
            "mime": validated.mime,
            "size": validated.size,
            "file_hash": validated.sha256,
            "storage_name": stored.name,
            "status": "queued",
            "error": None,
            "warnings": [],
            "uploaded_by": actor.email,
            "uploaded_at": utc_now_ms(),
            "processed_at": None,
        }
        job_id = await queue.enqueue(
            PROCESS_JOB,
            {"document_id": str(doc["_id"])},
            ref_type="document",
            ref_id=str(doc["_id"]),
            session=session,
        )
        doc["job_id"] = job_id
        await res.db["documents"].insert_one(doc, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="document.upload",
            entity_type="document",
            entity_id=str(doc["_id"]),
            new={
                k: doc[k]
                for k in (
                    "product_id",
                    "title",
                    "doc_type",
                    "version",
                    "filename",
                    "file_hash",
                    "size",
                    "supersedes",
                )
            },
        )
        return doc

    try:
        return await audited_transaction(res.mongo, work)
    except DuplicateKeyError:
        # Two uploads of the same file raced; the other one won.
        await raise_if_duplicate()
        raise AppError(409, "conflict", "Another upload of this document is in progress.") from None


async def reprocess_document(
    res: Resources, queue: JobQueue, actor: Actor, document_id: str, reason: str
) -> Document:
    oid = parse_document_id(document_id)
    if await queue.active_for("document", document_id):
        raise AppError(409, "already_processing", "This document is already being processed.")

    async def work(session: AsyncClientSession) -> Document:
        doc = await res.db["documents"].find_one({"_id": oid}, session=session)
        if doc is None:
            raise AppError(404, "not_found", "Document not found.")
        job_id = await queue.enqueue(
            PROCESS_JOB,
            {"document_id": document_id},
            ref_type="document",
            ref_id=document_id,
            session=session,
        )
        await res.db["documents"].update_one(
            {"_id": oid},
            {"$set": {"status": "queued", "error": None, "job_id": job_id}},
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="document.reprocess",
            entity_type="document",
            entity_id=document_id,
            old={"status": doc["status"]},
            new={"status": "queued"},
            reason=reason,
        )
        return {**doc, "status": "queued", "error": None, "job_id": job_id}

    return await audited_transaction(res.mongo, work)
