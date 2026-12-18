from __future__ import annotations

from typing import Annotated, Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.errors import AppError
from app.letters.service import question_public
from app.review.service import (
    MEANINGS,
    add_comment,
    approval_blockers,
    approve_and_sign,
    diff_drafts,
    export_letter,
    reject,
)
from app.workflow import parse_question_id

router = APIRouter(prefix="/api", tags=["review"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Commenter = Annotated[CurrentUser, Depends(require(Action.COMMENT))]
Signer = Annotated[CurrentUser, Depends(require(Action.DRAFT_SIGN))]
Rejecter = Annotated[CurrentUser, Depends(require(Action.DRAFT_REJECT))]
Exporter = Annotated[CurrentUser, Depends(require(Action.EXPORT_LETTER))]


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    draft_id: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=1024)
    meaning: Literal["approval", "review"] = "approval"


class RejectIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


async def _draft(request: Request, draft_id: str) -> dict[str, Any]:
    try:
        oid = ObjectId(draft_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Draft not found.") from exc
    d = await get_resources(request).db["drafts"].find_one({"_id": oid})
    if d is None:
        raise AppError(404, "not_found", "Draft not found.")
    return d


@router.get("/questions/{question_id}/comments")
async def comments(request: Request, question_id: str, _: Reader) -> dict[str, Any]:
    rows = (
        await get_resources(request)
        .db["comments"]
        .find({"question_id": question_id})
        .sort("created_at", 1)
        .to_list(500)
    )
    return {
        "comments": [
            {
                "id": str(c["_id"]),
                **{k: c[k] for k in ("author_email", "author_role", "text", "created_at")},
            }
            for c in rows
        ]
    }


@router.post("/questions/{question_id}/comments", status_code=201)
async def comment(
    request: Request, question_id: str, body: CommentIn, user: Commenter
) -> dict[str, Any]:
    c = await add_comment(get_resources(request), user.actor, question_id, body.text)
    return {"comment": {"id": str(c["_id"]), "text": c["text"]}}


@router.get("/drafts/{draft_a}/diff/{draft_b}")
async def diff(request: Request, draft_a: str, draft_b: str, _: Reader) -> dict[str, Any]:
    a, b = await _draft(request, draft_a), await _draft(request, draft_b)
    if a["question_id"] != b["question_id"]:
        raise AppError(422, "validation_error", "Versions belong to different questions.")
    return {"from_version": a["version"], "to_version": b["version"], "changes": diff_drafts(a, b)}


@router.get("/questions/{question_id}/approval")
async def approval(request: Request, question_id: str, user: Reader) -> dict[str, Any]:
    res = get_resources(request)
    q = await res.db["questions"].find_one({"_id": parse_question_id(question_id)})
    if q is None:
        raise AppError(404, "not_found", "Question not found.")
    signatures = (
        await res.db["signatures"]
        .find({"question_id": question_id})
        .sort("signed_at", -1)
        .to_list(50)
    )
    return {
        "blockers": await approval_blockers(res, user.actor, q),
        "meanings": MEANINGS,
        "signatures": [
            {
                k: s[k]
                for k in (
                    "draft_version",
                    "content_hash",
                    "signer_name",
                    "meaning_text",
                    "signed_at",
                    "signature_hash",
                )
            }
            for s in signatures
        ],
    }


@router.post("/questions/{question_id}/approve")
async def approve(
    request: Request, question_id: str, body: ApproveIn, user: Signer
) -> dict[str, Any]:
    s = await approve_and_sign(
        get_resources(request), user.actor, question_id, body.draft_id, body.password, body.meaning
    )
    return {
        "signature": {
            k: s[k]
            for k in (
                "draft_version",
                "content_hash",
                "signer_name",
                "meaning_text",
                "signed_at",
                "signature_hash",
            )
        }
    }


@router.post("/questions/{question_id}/reject")
async def do_reject(
    request: Request, question_id: str, body: RejectIn, user: Rejecter
) -> dict[str, Any]:
    q = await reject(get_resources(request), user.actor, question_id, body.reason)
    return {"question": question_public(q)}


@router.get("/letters/{letter_id}/export.docx")
async def export(request: Request, letter_id: str, user: Exporter) -> Response:
    name, content = await export_letter(get_resources(request), user.actor, letter_id)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
