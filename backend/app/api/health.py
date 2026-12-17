from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.db.checks import check_mongo, check_qdrant
from app.resources import Resources

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    res: Resources = request.app.state.resources
    mongo, qdrant = await asyncio.gather(
        check_mongo(res.mongo, res.settings.mongodb_db),
        check_qdrant(res.qdrant, res.qdrant_collections),
    )
    ok = bool(mongo["ok"] and qdrant["ok"])
    body: dict[str, Any] = {
        "status": "ready" if ok else "not_ready",
        "checks": {"mongodb": mongo, "qdrant": qdrant},
    }
    return JSONResponse(status_code=200 if ok else 503, content=body)
