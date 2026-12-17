"""Runs one job at a time: claims it, keeps its lease alive with heartbeats while the
handler works, and records success, a retry, or failure."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.jobs.queue import Job, JobQueue
from app.llm.errors import LLMOutputInvalidError, PromptTooLargeError, QuotaExhaustedError
from app.resources import Resources
from app.search.embeddings import Embedder

logger = logging.getLogger("app.jobs")


class PermanentJobError(Exception):
    """A failure that retrying cannot fix (for example an unreadable file)."""


class LeaseLostError(Exception):
    """Another worker took over the job (this worker's lease expired)."""


@dataclass
class JobContext:
    res: Resources
    queue: JobQueue
    job: Job
    worker_id: str
    embedder: Embedder
    _lease_ok: bool = field(default=True)

    async def progress(
        self, stage: str, done: int = 0, total: int = 0, message: str | None = None
    ) -> None:
        if not await self.queue.progress(self.job.id, self.worker_id, stage, done, total, message):
            self._lease_ok = False
            raise LeaseLostError(f"Lost the lease on job {self.job.id}")


class Handler(Protocol):
    async def run(self, ctx: JobContext) -> dict[str, Any]: ...

    async def on_failed(self, res: Resources, job: Job, error: str) -> None: ...


@dataclass
class JobRunner:
    res: Resources
    queue: JobQueue
    handlers: dict[str, Handler]
    embedder: Embedder
    worker_id: str
    heartbeat_seconds: float
    on_event: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None
    current: Job | None = None

    async def sweep(self) -> int:
        """Fail jobs whose workers died on their final attempt."""
        exhausted = await self.queue.fail_exhausted()
        for job in exhausted:
            logger.error("job_failed_exhausted", extra={"job_id": job.id, "job_type": job.type})
            handler = self.handlers.get(job.type)
            if handler:
                await handler.on_failed(self.res, job, "The worker stopped during every attempt.")
        return len(exhausted)

    async def run_once(self) -> bool:
        """Claim and run one job. Returns False if there was nothing to do."""
        await self.sweep()
        job = await self.queue.claim(self.worker_id)
        if job is None:
            return False
        await self.run_job(job)
        return True

    async def run_job(self, job: Job) -> None:
        self.current = job
        handler = self.handlers.get(job.type)
        started = time.perf_counter()
        log = {"job_id": job.id, "job_type": job.type, "attempt": job.attempts}
        logger.info("job_started", extra=log)
        if handler is None:
            await self.queue.fail(job, self.worker_id, f"Unknown job type {job.type!r}", False)
            self.current = None
            return
        ctx = JobContext(self.res, self.queue, job, self.worker_id, self.embedder)
        beat = asyncio.create_task(self._heartbeat(job))
        try:
            result = await handler.run(ctx)
        except asyncio.CancelledError:
            await self.queue.release(job, self.worker_id)
            logger.info("job_released_on_shutdown", extra=log)
            raise
        except LeaseLostError:
            logger.warning("job_lease_lost", extra=log)
        except QuotaExhaustedError as exc:
            await self.queue.wait_for_quota(job, self.worker_id, exc.resume_at, str(exc))
            logger.warning(
                "job_waiting_for_quota", extra={**log, "resume_at": exc.resume_at.isoformat()}
            )
        except (PermanentJobError, LLMOutputInvalidError, PromptTooLargeError) as exc:
            await self._failed(handler, job, str(exc), retryable=False, log=log)
        except Exception as exc:
            logger.exception("job_error", extra=log)
            await self._failed(handler, job, f"{type(exc).__name__}: {exc}", True, log)
        else:
            await self.queue.complete(job.id, self.worker_id, result)
            logger.info(
                "job_succeeded",
                extra={**log, "duration_ms": round((time.perf_counter() - started) * 1000)},
            )
        finally:
            beat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await beat
            self.current = None

    async def _failed(
        self, handler: Handler, job: Job, error: str, retryable: bool, log: dict[str, Any]
    ) -> None:
        status = await self.queue.fail(job, self.worker_id, error, retryable)
        logger.warning("job_failed_attempt", extra={**log, "new_status": status, "error": error})
        if status == "failed":
            await handler.on_failed(self.res, job, error)

    async def _heartbeat(self, job: Job) -> None:
        while True:
            await asyncio.sleep(self.heartbeat_seconds)
            if not await self.queue.heartbeat(job.id, self.worker_id):
                logger.warning("job_heartbeat_lost", extra={"job_id": job.id})
                return
