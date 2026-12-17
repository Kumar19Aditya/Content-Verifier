from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.audit.chain import AUDIT_COLLECTION
from app.audit.verify import verify_chain
from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action

router = APIRouter(prefix="/api/audit", tags=["audit"])

Auditor = Annotated[CurrentUser, Depends(require(Action.AUDIT_READ))]


@router.get("")
async def list_events(
    request: Request,
    _: Auditor,
    before_seq: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    action: str | None = Query(default=None, max_length=100),
    entity_type: str | None = Query(default=None, max_length=100),
    entity_id: str | None = Query(default=None, max_length=100),
) -> dict[str, Any]:
    """Newest first. Page with `before_seq` set to the last `seq` you received."""
    res = get_resources(request)
    query: dict[str, Any] = {}
    if before_seq is not None:
        query["seq"] = {"$lt": before_seq}
    if action:
        query["action"] = action
    if entity_type:
        query["entity_type"] = entity_type
    if entity_id:
        query["entity_id"] = entity_id
    events = (
        await res.db[AUDIT_COLLECTION]
        .find(query, {"_id": 0})
        .sort("seq", -1)
        .limit(limit + 1)
        .to_list(length=limit + 1)
    )
    has_more = len(events) > limit
    events = events[:limit]
    return {
        "events": events,
        "next_before_seq": events[-1]["seq"] if has_more and events else None,
    }


@router.get("/verify")
async def verify(request: Request, _: Auditor) -> dict[str, Any]:
    result = await verify_chain(get_resources(request).db)
    return result.to_dict()
