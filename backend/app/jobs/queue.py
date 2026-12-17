"""A MongoDB-backed job queue with leases.

A worker claims a job atomically and holds a lease on it, extending the lease with
heartbeats while it works. If the worker dies, the lease runs out and another worker claims
the job again. Each claim counts as an attempt. After `max_attempts` the job fails with a
clear reason instead of looping forever. Handlers must be idempotent, so re-running a job
after a crash is safe.

Job statuses: queued -> running -> succeeded | failed. A job that needs the Groq API when
the day's quota is used up becomes `waiting_for_quota` with a resume time; it is not lost and
runs again automatically after that time, without using up an attempt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import utc_now_ms
from app.db.mongo import Document

JOBS = "jobs"
ACTIVE_STATUSES = ("queued", "running", "waiting_for_quota")


@dataclass(frozen=True)
class Job:
    id: str
    type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    ref_type: str | None
    ref_id: str | None

    @classmethod
    def from_doc(cls, doc: Document) -> Job:
        return cls(
            id=str(doc["_id"]),
            type=doc["type"],
            payload=doc.get("payload", {}),
            attempts=int(doc.get("attempts", 0)),
            max_attempts=int(doc.get("max_attempts", 1)),
            ref_type=doc.get("ref_type"),
            ref_id=doc.get("ref_id"),
        )


def job_oid(job_id: str) -> ObjectId:
    try:
        return ObjectId(job_id)
    except (InvalidId, TypeError) as exc:
        raise ValueError(f"Invalid job id: {job_id!r}") from exc


class JobQueue:
    def __init__(
        self,
        db: AsyncDatabase[Document],
        *,
        lease_seconds: int,
        max_attempts: int,
        retry_base_seconds: float = 5.0,
    ) -> None:
        self.db = db
        self.lease = timedelta(seconds=lease_seconds)
        self.max_attempts = max_attempts
        self.retry_base_seconds = retry_base_seconds

    async def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        ref_type: str | None = None,
        ref_id: str | None = None,
        session: AsyncClientSession | None = None,
    ) -> str:
        now = utc_now_ms()
        doc: Document = {
            "type": job_type,
            "payload": payload,
            "status": "queued",
            "attempts": 0,
            "max_attempts": self.max_attempts,
            "run_after": now,
            "lease_owner": None,
            "lease_expires_at": None,
            "progress": {"stage": "queued", "done": 0, "total": 0, "message": None},
            "error": None,
            "result": None,
            "ref_type": ref_type,
            "ref_id": ref_id,
            "created_at": now,
            "updated_at": now,
            "finished_at": None,
        }
        result = await self.db[JOBS].insert_one(doc, session=session)
        return str(result.inserted_id)

    async def claim(self, worker_id: str) -> Job | None:
        """Atomically take the oldest runnable job: queued and due, or running with an
        expired lease (its worker died). Each claim uses one attempt."""
        now = utc_now_ms()
        doc = await self.db[JOBS].find_one_and_update(
            {
                "$or": [
                    {
                        "status": {"$in": ["queued", "waiting_for_quota"]},
                        "run_after": {"$lte": now},
                    },
                    {"status": "running", "lease_expires_at": {"$lt": now}},
                ],
                "$expr": {"$lt": ["$attempts", "$max_attempts"]},
            },
            {
                "$set": {
                    "status": "running",
                    "lease_owner": worker_id,
                    "lease_expires_at": now + self.lease,
                    "started_at": now,
                    "updated_at": now,
                },
                "$inc": {"attempts": 1},
            },
            sort=[("run_after", 1), ("created_at", 1)],
            return_document=ReturnDocument.AFTER,
        )
        return Job.from_doc(doc) if doc else None

    def _owned(self, job_id: str, worker_id: str) -> Document:
        return {"_id": job_oid(job_id), "status": "running", "lease_owner": worker_id}

    async def heartbeat(self, job_id: str, worker_id: str) -> bool:
        """Extend the lease. Returns False if this worker no longer holds the job."""
        now = utc_now_ms()
        result = await self.db[JOBS].update_one(
            self._owned(job_id, worker_id),
            {"$set": {"lease_expires_at": now + self.lease, "updated_at": now}},
        )
        return result.modified_count == 1

    async def progress(
        self,
        job_id: str,
        worker_id: str,
        stage: str,
        done: int = 0,
        total: int = 0,
        message: str | None = None,
    ) -> bool:
        now = utc_now_ms()
        result = await self.db[JOBS].update_one(
            self._owned(job_id, worker_id),
            {
                "$set": {
                    "progress": {"stage": stage, "done": done, "total": total, "message": message},
                    "lease_expires_at": now + self.lease,
                    "updated_at": now,
                }
            },
        )
        return result.modified_count == 1

    async def complete(
        self, job_id: str, worker_id: str, result: dict[str, Any] | None = None
    ) -> bool:
        now = utc_now_ms()
        res = await self.db[JOBS].update_one(
            self._owned(job_id, worker_id),
            {
                "$set": {
                    "status": "succeeded",
                    "result": result,
                    "error": None,
                    "lease_owner": None,
                    "lease_expires_at": None,
                    "progress.stage": "done",
                    "finished_at": now,
                    "updated_at": now,
                }
            },
        )
        return res.modified_count == 1

    async def fail(self, job: Job, worker_id: str, error: str, retryable: bool) -> str:
        """Record a failure. Returns the new status: 'queued' (will retry) or 'failed'."""
        now = utc_now_ms()
        if retryable and job.attempts < job.max_attempts:
            delay = self.retry_base_seconds * (2 ** (job.attempts - 1))
            update: Document = {
                "status": "queued",
                "run_after": now + timedelta(seconds=min(delay, 300)),
                "error": error,
                "lease_owner": None,
                "lease_expires_at": None,
                "progress.stage": "retry_scheduled",
                "updated_at": now,
            }
            new_status = "queued"
        else:
            update = {
                "status": "failed",
                "error": error,
                "lease_owner": None,
                "lease_expires_at": None,
                "progress.stage": "failed",
                "finished_at": now,
                "updated_at": now,
            }
            new_status = "failed"
        await self.db[JOBS].update_one(self._owned(job.id, worker_id), {"$set": update})
        return new_status

    async def wait_for_quota(
        self, job: Job, worker_id: str, resume_at: datetime, reason: str
    ) -> None:
        """Park the job until the quota resets, without counting the attempt."""
        now = utc_now_ms()
        await self.db[JOBS].update_one(
            self._owned(job.id, worker_id),
            {
                "$set": {
                    "status": "waiting_for_quota",
                    "run_after": resume_at,
                    "resume_at": resume_at,
                    "error": reason,
                    "lease_owner": None,
                    "lease_expires_at": None,
                    "progress.stage": "waiting_for_quota",
                    "progress.message": f"Groq quota used up; resumes {resume_at.isoformat()}",
                    "updated_at": now,
                },
                "$inc": {"attempts": -1},
            },
        )

    async def release(self, job: Job, worker_id: str) -> None:
        """Give a job back after a clean shutdown, without counting the attempt."""
        now = utc_now_ms()
        await self.db[JOBS].update_one(
            self._owned(job.id, worker_id),
            {
                "$set": {
                    "status": "queued",
                    "run_after": now,
                    "lease_owner": None,
                    "lease_expires_at": None,
                    "progress.stage": "requeued_on_shutdown",
                    "updated_at": now,
                },
                "$inc": {"attempts": -1},
            },
        )

    async def fail_exhausted(self) -> list[Job]:
        """Fail jobs whose worker died on their last allowed attempt. Returns those jobs."""
        now = utc_now_ms()
        failed: list[Job] = []
        while True:
            doc = await self.db[JOBS].find_one_and_update(
                {
                    "status": "running",
                    "lease_expires_at": {"$lt": now},
                    "$expr": {"$gte": ["$attempts", "$max_attempts"]},
                },
                {
                    "$set": {
                        "status": "failed",
                        "error": "The worker stopped during every allowed attempt "
                        "(lease expired). See the worker log.",
                        "lease_owner": None,
                        "lease_expires_at": None,
                        "progress.stage": "failed",
                        "finished_at": now,
                        "updated_at": now,
                    }
                },
                return_document=ReturnDocument.AFTER,
            )
            if doc is None:
                return failed
            failed.append(Job.from_doc(doc))

    async def get(self, job_id: str) -> Document | None:
        try:
            oid = job_oid(job_id)
        except ValueError:
            return None
        return await self.db[JOBS].find_one({"_id": oid})

    async def active_for(self, ref_type: str, ref_id: str) -> Document | None:
        return await self.db[JOBS].find_one(
            {"ref_type": ref_type, "ref_id": ref_id, "status": {"$in": list(ACTIVE_STATUSES)}}
        )


def public_job(doc: Document) -> dict[str, Any]:
    keys = (
        "type",
        "status",
        "attempts",
        "max_attempts",
        "progress",
        "error",
        "result",
        "ref_type",
        "ref_id",
        "created_at",
        "updated_at",
        "finished_at",
        "run_after",
        "resume_at",
    )
    out: dict[str, Any] = {"id": str(doc["_id"])}
    out.update({k: doc.get(k) for k in keys})
    return out


def lease_expired(doc: Document, now: datetime) -> bool:
    expires = doc.get("lease_expires_at")
    return bool(doc.get("status") == "running" and expires is not None and expires < now)
