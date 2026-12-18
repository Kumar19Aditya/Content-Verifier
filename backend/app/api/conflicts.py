from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.conflicts.service import SCAN_JOB, conflict_public, resolve_conflict
from app.errors import AppError
from app.jobs.handlers import make_queue

router = APIRouter(prefix="/api/conflicts", tags=["conflicts"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Resolver = Annotated[CurrentUser, Depends(require(Action.CONFLICT_RESOLVE))]
Manager = Annotated[CurrentUser, Depends(require(Action.PRODUCT_MANAGE))]


class ResolveIn(BaseModel):
    resolution: Literal["corrected", "accepted_difference", "not_a_conflict"]
    reason: str = Field(min_length=5, max_length=2000)


class ScanIn(BaseModel):
    product_id: str = Field(min_length=1, max_length=50)


@router.get("")
async def list_conflicts(
    request: Request,
    _: Reader,
    status: str | None = Query(default=None, max_length=20),
    question_id: str | None = Query(default=None, max_length=50),
    product_id: str | None = Query(default=None, max_length=50),
) -> dict[str, Any]:
    query: dict[str, Any] = {}
    if status:
        query["status"] = status
    if question_id:
        query["question_ids"] = question_id
    if product_id:
        query["product_id"] = product_id
    rows = (
        await get_resources(request)
        .db["conflicts"]
        .find(query)
        .sort([("status", -1), ("created_at", -1)])
        .to_list(length=1000)
    )
    order = {"critical": 0, "major": 1, "minor": 2}
    rows.sort(key=lambda c: (c["status"] != "open", order.get(c["severity"], 3)))
    return {"conflicts": [conflict_public(c) for c in rows]}


@router.post("/{conflict_id}/resolve")
async def resolve(
    request: Request, conflict_id: str, body: ResolveIn, user: Resolver
) -> dict[str, Any]:
    c = await resolve_conflict(
        get_resources(request), user.actor, conflict_id, body.resolution, body.reason
    )
    return {"conflict": conflict_public(c)}


@router.post("/scan", status_code=202)
async def scan(request: Request, body: ScanIn, _: Manager) -> dict[str, Any]:
    res = get_resources(request)
    queue = make_queue(res)
    if await queue.active_for("product", body.product_id):
        raise AppError(409, "already_scanning", "A scan is already running.")
    job_id = await queue.enqueue(
        SCAN_JOB, {"product_id": body.product_id}, ref_type="product", ref_id=body.product_id
    )
    return {"job_id": job_id}
