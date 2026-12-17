from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.errors import AppError
from app.jobs.handlers import make_queue
from app.jobs.queue import public_job

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]


@router.get("/{job_id}")
async def get_job(request: Request, job_id: str, _: Reader) -> dict[str, Any]:
    job = await make_queue(get_resources(request)).get(job_id)
    if job is None:
        raise AppError(404, "not_found", "Job not found.")
    return {"job": public_job(job)}
