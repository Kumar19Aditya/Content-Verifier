from __future__ import annotations

from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.documents.service import (
    DOC_TYPES,
    parse_document_id,
    reprocess_document,
    to_public,
    upload_document,
)
from app.documents.validation import receive_upload
from app.errors import AppError
from app.jobs.handlers import make_queue

router = APIRouter(prefix="/api/documents", tags=["documents"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Uploader = Annotated[CurrentUser, Depends(require(Action.DOCUMENT_UPLOAD))]


class ReprocessRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.get("/types")
async def document_types(_: Reader) -> dict[str, list[str]]:
    return {"doc_types": list(DOC_TYPES)}


@router.get("")
async def list_documents(
    request: Request,
    _: Reader,
    product_id: str | None = Query(default=None, max_length=50),
    current_only: bool = Query(default=False),
) -> dict[str, Any]:
    res = get_resources(request)
    query: dict[str, Any] = {}
    if product_id:
        query["product_id"] = product_id
    if current_only:
        query["is_current"] = True
    docs = (
        await res.db["documents"]
        .find(query)
        .sort([("title_key", 1), ("version", -1)])
        .to_list(length=2000)
    )
    job_ids = [ObjectId(d["job_id"]) for d in docs if d.get("job_id")]
    jobs = {str(j["_id"]): j async for j in res.db["jobs"].find({"_id": {"$in": job_ids}})}
    return {"documents": [to_public(d, jobs.get(d.get("job_id", ""))) for d in docs]}


@router.post("", status_code=201)
async def upload(
    request: Request,
    user: Uploader,
    file: Annotated[UploadFile, File()],
    product_id: Annotated[str, Form(max_length=50)],
    doc_type: Annotated[str, Form(max_length=40)],
    title: Annotated[str | None, Form(max_length=300)] = None,
) -> dict[str, Any]:
    res = get_resources(request)
    s = res.settings
    validated = await receive_upload(
        file,
        s.upload_dir / "tmp",
        s.max_upload_mb * 1024 * 1024,
        s.max_docx_uncompressed_mb * 1024 * 1024,
    )
    default_title = validated.original_name.rsplit(".", 1)[0].replace("_", " ")
    doc = await upload_document(
        res,
        make_queue(res),
        user.actor,
        product_id=product_id,
        title=title or default_title,
        doc_type=doc_type,
        validated=validated,
    )
    return {"document": to_public(doc)}


async def _load(request: Request, document_id: str) -> dict[str, Any]:
    res = get_resources(request)
    doc = await res.db["documents"].find_one({"_id": parse_document_id(document_id)})
    if doc is None:
        raise AppError(404, "not_found", "Document not found.")
    return doc


@router.get("/{document_id}")
async def get_document(request: Request, document_id: str, _: Reader) -> dict[str, Any]:
    doc = await _load(request, document_id)
    job = await make_queue(get_resources(request)).get(doc["job_id"]) if doc.get("job_id") else None
    versions = (
        await get_resources(request)
        .db["documents"]
        .find(
            {"product_id": doc["product_id"], "title_key": doc["title_key"]},
            {"version": 1, "status": 1, "is_current": 1, "uploaded_at": 1},
        )
        .sort("version", -1)
        .to_list(length=200)
    )
    return {
        "document": to_public(doc, job),
        "versions": [
            {
                "id": str(v["_id"]),
                "version": v["version"],
                "status": v["status"],
                "is_current": v.get("is_current", False),
                "uploaded_at": v.get("uploaded_at"),
            }
            for v in versions
        ],
    }


@router.get("/{document_id}/chunks")
async def get_chunks(
    request: Request,
    document_id: str,
    _: Reader,
    page: int | None = Query(default=None, ge=1),
) -> dict[str, Any]:
    doc = await _load(request, document_id)
    query: dict[str, Any] = {"document_id": str(doc["_id"])}
    if page is not None:
        query["page_start"] = {"$lte": page}
        query["page_end"] = {"$gte": page}
    chunks = (
        await get_resources(request)
        .db["chunks"]
        .find(query, {"text_hash": 0})
        .sort("position", 1)
        .to_list(length=5000)
    )
    return {"chunks": chunks}


@router.get("/{document_id}/file")
async def get_file(request: Request, document_id: str, _: Reader) -> FileResponse:
    doc = await _load(request, document_id)
    path = get_resources(request).settings.upload_dir / doc["storage_name"]
    if not path.exists():
        raise AppError(404, "file_missing", "The stored file is missing.")
    return FileResponse(
        path,
        media_type=doc["mime"],
        filename=doc["filename"],
        content_disposition_type="inline" if doc["file_kind"] == "pdf" else "attachment",
        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"},
    )


@router.post("/{document_id}/reprocess")
async def reprocess(
    request: Request, document_id: str, body: ReprocessRequest, user: Uploader
) -> dict[str, Any]:
    res = get_resources(request)
    doc = await reprocess_document(res, make_queue(res), user.actor, document_id, body.reason)
    return {"document": to_public(doc)}
