from __future__ import annotations

from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.documents.validation import receive_upload
from app.errors import AppError
from app.jobs.handlers import make_queue
from app.letters.service import (
    letter_public,
    parse_letter_id,
    question_public,
    resplit_letter,
    upload_letter,
)

router = APIRouter(prefix="/api/letters", tags=["letters"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Uploader = Annotated[CurrentUser, Depends(require(Action.LETTER_UPLOAD))]


class ResplitRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.get("")
async def list_letters(
    request: Request, _: Reader, product_id: str | None = Query(default=None, max_length=50)
) -> dict[str, Any]:
    res = get_resources(request)
    query: dict[str, Any] = {"product_id": product_id} if product_id else {}
    letters = (
        await res.db["letters"]
        .find(query, {"pages": 0})
        .sort("uploaded_at", -1)
        .to_list(length=1000)
    )
    job_ids = [ObjectId(x["job_id"]) for x in letters if x.get("job_id")]
    jobs = {str(j["_id"]): j async for j in res.db["jobs"].find({"_id": {"$in": job_ids}})}
    counts = {
        row["_id"]: row
        async for row in await res.db["questions"].aggregate(
            [
                {"$match": {"status": {"$nin": ["merged", "split"]}}},
                {
                    "$group": {
                        "_id": "$letter_id",
                        "total": {"$sum": 1},
                        "approved": {"$sum": {"$cond": [{"$eq": ["$status", "approved"]}, 1, 0]}},
                    }
                },
            ]
        )
    }
    out = []
    for x in letters:
        item = letter_public(x, jobs.get(x.get("job_id", "")))
        c = counts.get(str(x["_id"]), {})
        item["progress"] = {"total": c.get("total", 0), "approved": c.get("approved", 0)}
        out.append(item)
    return {"letters": out}


@router.post("", status_code=201)
async def upload(
    request: Request,
    user: Uploader,
    file: Annotated[UploadFile, File()],
    product_id: Annotated[str, Form(max_length=50)],
    regulator: Annotated[str, Form(min_length=1, max_length=80)],
    country: Annotated[str, Form(min_length=1, max_length=40)],
    title: Annotated[str | None, Form(max_length=300)] = None,
    received_date: Annotated[str | None, Form(max_length=10)] = None,
    deadline: Annotated[str | None, Form(max_length=10)] = None,
) -> dict[str, Any]:
    res = get_resources(request)
    s = res.settings
    validated = await receive_upload(
        file,
        s.upload_dir / "tmp",
        s.max_upload_mb * 1024 * 1024,
        s.max_docx_uncompressed_mb * 1024 * 1024,
    )
    letter = await upload_letter(
        res,
        make_queue(res),
        user.actor,
        product_id=product_id,
        regulator=regulator,
        country=country,
        title=title or validated.original_name.rsplit(".", 1)[0],
        received_date=received_date,
        deadline=deadline,
        validated=validated,
    )
    return {"letter": letter_public(letter)}


async def _load(request: Request, letter_id: str) -> dict[str, Any]:
    letter = (
        await get_resources(request).db["letters"].find_one({"_id": parse_letter_id(letter_id)})
    )
    if letter is None:
        raise AppError(404, "not_found", "Letter not found.")
    return letter


@router.get("/{letter_id}")
async def get_letter(request: Request, letter_id: str, _: Reader) -> dict[str, Any]:
    res = get_resources(request)
    letter = await _load(request, letter_id)
    job = await make_queue(res).get(letter["job_id"]) if letter.get("job_id") else None
    questions = (
        await res.db["questions"]
        .find({"letter_id": letter_id, "status": {"$nin": ["merged", "split"]}})
        .sort("position", 1)
        .to_list(length=1000)
    )
    return {
        "letter": letter_public(letter, job),
        "pages": letter.get("pages", []),
        "questions": [question_public(q) for q in questions],
    }


@router.get("/{letter_id}/file")
async def get_file(request: Request, letter_id: str, _: Reader) -> FileResponse:
    letter = await _load(request, letter_id)
    path = get_resources(request).settings.upload_dir / letter["storage_name"]
    if not path.exists():
        raise AppError(404, "file_missing", "The stored file is missing.")
    return FileResponse(
        path,
        media_type=letter["mime"],
        filename=letter["filename"],
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"},
    )


@router.post("/{letter_id}/split")
async def resplit(
    request: Request, letter_id: str, body: ResplitRequest, user: Uploader
) -> dict[str, Any]:
    res = get_resources(request)
    letter = await resplit_letter(res, make_queue(res), user.actor, letter_id, body.reason)
    return {"letter": letter_public(letter)}
