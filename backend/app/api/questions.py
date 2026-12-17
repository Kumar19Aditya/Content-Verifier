from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.errors import AppError
from app.letters.service import (
    assign_question,
    edit_question,
    merge_questions,
    question_public,
    split_question,
)
from app.letters.topics import TOPIC_LABELS, Topic
from app.search.embeddings import get_embedder
from app.search.retrieval import gather_evidence, passage_public, precedent_public
from app.workflow import STATUSES, parse_question_id

router = APIRouter(prefix="/api/questions", tags=["questions"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Editor = Annotated[CurrentUser, Depends(require(Action.QUESTION_EDIT))]
Assigner = Annotated[CurrentUser, Depends(require(Action.QUESTION_ASSIGN))]


class EditRequest(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=5000)
    topic: Topic | None = None
    deadline: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    page: int | None = Field(default=None, ge=1, le=10_000)
    reason: str = Field(min_length=3, max_length=1000)


class MergeRequest(BaseModel):
    question_ids: list[str] = Field(min_length=2, max_length=20)
    reason: str = Field(min_length=3, max_length=1000)


class SplitRequest(BaseModel):
    parts: list[str] = Field(min_length=2, max_length=10)
    reason: str = Field(min_length=3, max_length=1000)


class AssignRequest(BaseModel):
    assignee_id: str = Field(min_length=1, max_length=50)


@router.get("/meta")
async def meta(_: Reader) -> dict[str, Any]:
    return {"statuses": list(STATUSES), "topics": TOPIC_LABELS}


@router.get("/assignees")
async def assignees(request: Request, _: Assigner) -> dict[str, Any]:
    users = (
        await get_resources(request)
        .db["users"]
        .find({"role": "expert", "active": True}, {"name": 1, "email": 1})
        .sort("name", 1)
        .to_list(length=500)
    )
    return {
        "assignees": [{"id": str(u["_id"]), "name": u["name"], "email": u["email"]} for u in users]
    }


@router.get("")
async def list_questions(
    request: Request,
    user: Reader,
    status: str | None = Query(default=None, max_length=30),
    letter_id: str | None = Query(default=None, max_length=50),
    mine: bool = Query(default=False),
    topic: str | None = Query(default=None, max_length=40),
) -> dict[str, Any]:
    query: dict[str, Any] = {"status": {"$nin": ["merged", "split"]}}
    if status:
        query["status"] = status
    if letter_id:
        query["letter_id"] = letter_id
    if mine:
        query["assignee_id"] = user.id
    if topic:
        query["topic"] = topic
    rows = (
        await get_resources(request)
        .db["questions"]
        .find(query)
        .sort([("deadline", 1), ("letter_id", 1), ("position", 1)])
        .to_list(length=2000)
    )
    return {"questions": [question_public(q) for q in rows]}


@router.get("/{question_id}")
async def get_question(request: Request, question_id: str, _: Reader) -> dict[str, Any]:
    q = (
        await get_resources(request)
        .db["questions"]
        .find_one({"_id": parse_question_id(question_id)})
    )
    if q is None:
        raise AppError(404, "not_found", "Question not found.")
    return {"question": question_public(q)}


@router.get("/{question_id}/evidence")
async def evidence(request: Request, question_id: str, _: Reader) -> dict[str, Any]:
    """Best passages from current dossier versions, and similar past answers."""
    res = get_resources(request)
    q = await res.db["questions"].find_one({"_id": parse_question_id(question_id)})
    if q is None:
        raise AppError(404, "not_found", "Question not found.")
    found = await gather_evidence(res, get_embedder(res.settings), q["text"], q["product_id"])
    return {
        "passages": [passage_public(h) for h in found.passages],
        "precedents": [precedent_public(h) for h in found.precedents],
        "best_score": found.best_score,
        "weak": found.weak,
        "min_score": res.settings.evidence_min_score,
        "timings_ms": found.timings_ms,
    }


@router.patch("/{question_id}")
async def edit(
    request: Request, question_id: str, body: EditRequest, user: Editor
) -> dict[str, Any]:
    changes = body.model_dump(exclude={"reason"}, exclude_none=True)
    if not changes:
        raise AppError(422, "validation_error", "Nothing to change.")
    q = await edit_question(get_resources(request), user.actor, question_id, changes, body.reason)
    return {"question": question_public(q)}


@router.post("/merge", status_code=201)
async def merge(request: Request, body: MergeRequest, user: Editor) -> dict[str, Any]:
    q = await merge_questions(get_resources(request), user.actor, body.question_ids, body.reason)
    return {"question": question_public(q)}


@router.post("/{question_id}/split", status_code=201)
async def split(
    request: Request, question_id: str, body: SplitRequest, user: Editor
) -> dict[str, Any]:
    created = await split_question(
        get_resources(request), user.actor, question_id, body.parts, body.reason
    )
    return {"questions": [question_public(q) for q in created]}


@router.post("/{question_id}/assign")
async def assign(
    request: Request, question_id: str, body: AssignRequest, user: Assigner
) -> dict[str, Any]:
    q = await assign_question(get_resources(request), user.actor, question_id, body.assignee_id)
    return {"question": question_public(q)}
