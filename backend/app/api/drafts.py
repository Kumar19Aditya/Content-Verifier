from __future__ import annotations

from typing import Annotated, Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.drafting.service import draft_public, request_draft, save_edited_draft
from app.errors import AppError
from app.jobs.handlers import make_queue
from app.workflow import parse_question_id, transition

router = APIRouter(prefix="/api", tags=["drafts"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Generator = Annotated[CurrentUser, Depends(require(Action.DRAFT_GENERATE))]
Editor = Annotated[CurrentUser, Depends(require(Action.DRAFT_EDIT))]


class CitationIn(BaseModel):
    chunk_id: str = Field(min_length=3, max_length=80)
    quote: str = Field(min_length=3, max_length=1500)


class ClaimIn(BaseModel):
    text: str = Field(min_length=3, max_length=3000)
    citations: list[CitationIn] = Field(max_length=10)


class DraftIn(BaseModel):
    answer_status: Literal["answered", "insufficient_evidence"]
    claims: list[ClaimIn] = Field(max_length=60)
    missing_information: list[str] = Field(default_factory=list, max_length=30)


class TransitionIn(BaseModel):
    to: Literal["drafting", "in_review", "pending_approval"]
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/questions/{question_id}/drafts/generate", status_code=202)
async def generate(request: Request, question_id: str, user: Generator) -> dict[str, Any]:
    res = get_resources(request)
    job_id = await request_draft(res, make_queue(res), user.actor, question_id)
    return {"job_id": job_id}


@router.get("/questions/{question_id}/drafts")
async def list_drafts(request: Request, question_id: str, _: Reader) -> dict[str, Any]:
    res = get_resources(request)
    parse_question_id(question_id)
    drafts = (
        await res.db["drafts"]
        .find({"question_id": question_id})
        .sort("version", -1)
        .to_list(length=200)
    )
    job = await make_queue(res).active_for("question", question_id)
    return {
        "drafts": [
            {
                "id": str(d["_id"]),
                "version": d["version"],
                "source": d["source"],
                "answer_status": d["answer_status"],
                "created_by": d["created_by"],
                "created_at": d["created_at"],
                "claims": len(d["claims"]),
            }
            for d in drafts
        ],
        "latest": draft_public(drafts[0]) if drafts else None,
        "active_job": {
            "id": str(job["_id"]),
            "status": job["status"],
            "progress": job.get("progress"),
            "resume_at": job.get("resume_at"),
        }
        if job
        else None,
    }


@router.get("/drafts/{draft_id}")
async def get_draft(request: Request, draft_id: str, _: Reader) -> dict[str, Any]:
    try:
        oid = ObjectId(draft_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Draft not found.") from exc
    draft = await get_resources(request).db["drafts"].find_one({"_id": oid})
    if draft is None:
        raise AppError(404, "not_found", "Draft not found.")
    return {"draft": draft_public(draft)}


@router.post("/questions/{question_id}/drafts", status_code=201)
async def save(request: Request, question_id: str, body: DraftIn, user: Editor) -> dict[str, Any]:
    res = get_resources(request)
    draft = await save_edited_draft(
        res,
        make_queue(res),
        user.actor,
        question_id,
        answer_status=body.answer_status,
        claims=[c.model_dump() for c in body.claims],
        missing_information=body.missing_information,
    )
    return {"draft": draft_public(draft)}


@router.post("/questions/{question_id}/transition")
async def move(
    request: Request, question_id: str, body: TransitionIn, user: Reader
) -> dict[str, Any]:
    """Expert-driven moves; roles are checked by the workflow rules. Approval and rejection
    have their own endpoints."""
    from app.letters.service import question_public

    q = await transition(get_resources(request), user.actor, question_id, body.to, body.reason)
    return {"question": question_public(q)}
