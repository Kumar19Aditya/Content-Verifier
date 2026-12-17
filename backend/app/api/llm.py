from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.llm.limiter import Limiter

router = APIRouter(prefix="/api/llm", tags=["llm"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]


@router.get("/usage")
async def usage(request: Request, _: Reader) -> dict[str, Any]:
    """Requests and tokens used and left today for each model (shared by all processes)."""
    res = get_resources(request)
    s = res.settings
    limiter = Limiter(
        res.db, {s.llm_model_small: s.groq_limits_small, s.llm_model_large: s.groq_limits_large}
    )
    waiting = await res.db["jobs"].count_documents({"status": "waiting_for_quota"})
    return {
        "models": await limiter.usage(),
        "jobs_waiting_for_quota": waiting,
        "api_key_configured": s.groq_api_key is not None,
    }
