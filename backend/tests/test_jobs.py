from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import utc_now_ms
from app.config import Settings
from app.db.mongo import Document
from app.jobs.queue import JOBS, Job, JobQueue
from app.jobs.runner import JobContext, JobRunner, PermanentJobError
from app.resources import Resources
from app.search.embeddings import FakeEmbedder
from tests.conftest import TEST_PREFIX


@pytest.fixture
async def job_db(
    resources: Resources, test_settings: Settings
) -> AsyncIterator[AsyncDatabase[Document]]:
    """A private database, so these runners never see other tests' jobs."""
    name = f"{test_settings.mongodb_db}_j{uuid.uuid4().hex[:6]}"
    assert name.startswith(TEST_PREFIX)
    yield resources.mongo[name]
    await resources.mongo.drop_database(name)


@pytest.fixture
def queue(job_db: AsyncDatabase[Document]) -> JobQueue:
    return JobQueue(job_db, lease_seconds=30, max_attempts=3, retry_base_seconds=0.0)


async def _expire_lease(queue: JobQueue, job_id: str) -> None:
    await queue.db[JOBS].update_one(
        {"_id": ObjectId(job_id)},
        {"$set": {"lease_expires_at": utc_now_ms() - timedelta(seconds=1)}},
    )


async def test_claim_is_exclusive(queue: JobQueue) -> None:
    job_id = await queue.enqueue("test.a", {"n": 1})
    claims = await asyncio.gather(*(queue.claim(f"w{i}") for i in range(8)))
    winners = [c for c in claims if c is not None and c.id == job_id]
    assert len(winners) == 1
    assert winners[0].attempts == 1


async def test_running_job_with_live_lease_is_not_reclaimed(queue: JobQueue) -> None:
    await queue.enqueue("test.a", {})
    assert await queue.claim("w1") is not None
    assert await queue.claim("w2") is None


async def test_expired_lease_is_reclaimed_by_another_worker(
    queue: JobQueue, resources: Resources
) -> None:
    job_id = await queue.enqueue("test.a", {})
    first = await queue.claim("dead-worker")
    assert first is not None
    await _expire_lease(queue, job_id)
    second = await queue.claim("w2")
    assert second is not None and second.id == job_id
    assert second.attempts == 2
    # The dead worker can no longer update or complete it.
    assert not await queue.heartbeat(job_id, "dead-worker")
    assert not await queue.complete(job_id, "dead-worker")
    assert await queue.complete(job_id, "w2", {"ok": True})


async def test_retry_then_fail_after_max_attempts(queue: JobQueue) -> None:
    job_id = await queue.enqueue("test.a", {})
    statuses = []
    for _ in range(3):
        job = await queue.claim("w1")
        assert job is not None and job.id == job_id
        statuses.append(await queue.fail(job, "w1", "boom", retryable=True))
    assert statuses == ["queued", "queued", "failed"]
    assert await queue.claim("w1") is None
    doc = await queue.get(job_id)
    assert doc is not None and doc["status"] == "failed" and doc["error"] == "boom"


async def test_exhausted_after_crashes_is_failed(queue: JobQueue, resources: Resources) -> None:
    job_id = await queue.enqueue("test.a", {})
    for i in range(3):
        job = await queue.claim(f"crashing-{i}")
        assert job is not None
        await _expire_lease(queue, job_id)
    assert await queue.claim("w") is None
    failed = await queue.fail_exhausted()
    assert [j.id for j in failed] == [job_id]
    doc = await queue.get(job_id)
    assert doc is not None and doc["status"] == "failed"
    assert "every allowed attempt" in doc["error"]


async def test_release_does_not_use_an_attempt(queue: JobQueue) -> None:
    job_id = await queue.enqueue("test.a", {})
    job = await queue.claim("w1")
    assert job is not None
    await queue.release(job, "w1")
    again = await queue.claim("w2")
    assert again is not None and again.id == job_id and again.attempts == 1


# ---- Runner -----------------------------------------------------------------------------


class _Recorder:
    def __init__(self, behaviour: str) -> None:
        self.behaviour = behaviour
        self.runs = 0
        self.failed: list[str] = []

    async def run(self, ctx: JobContext) -> dict[str, Any]:
        self.runs += 1
        await ctx.progress("working", 1, 2)
        if self.behaviour == "permanent":
            raise PermanentJobError("cannot be fixed")
        if self.behaviour == "flaky" and self.runs < 2:
            raise RuntimeError("temporary glitch")
        if self.behaviour == "slow":
            await asyncio.sleep(30)
        return {"runs": self.runs}

    async def on_failed(self, res: Resources, job: Job, error: str) -> None:
        self.failed.append(error)


def _runner(resources: Resources, queue: JobQueue, handler: _Recorder) -> JobRunner:
    return JobRunner(
        res=resources,
        queue=queue,
        handlers={"test.job": handler},
        embedder=FakeEmbedder(),
        worker_id="runner-1",
        heartbeat_seconds=0.05,
    )


async def test_runner_retries_transient_errors(queue: JobQueue, resources: Resources) -> None:
    handler = _Recorder("flaky")
    runner = _runner(resources, queue, handler)
    job_id = await queue.enqueue("test.job", {})
    assert await runner.run_once()
    assert await runner.run_once()
    doc = await queue.get(job_id)
    assert doc is not None and doc["status"] == "succeeded" and doc["attempts"] == 2
    assert doc["result"] == {"runs": 2}


async def test_runner_does_not_retry_permanent_errors(
    queue: JobQueue, resources: Resources
) -> None:
    handler = _Recorder("permanent")
    runner = _runner(resources, queue, handler)
    job_id = await queue.enqueue("test.job", {})
    await runner.run_once()
    doc = await queue.get(job_id)
    assert doc is not None and doc["status"] == "failed" and doc["attempts"] == 1
    assert handler.failed == ["cannot be fixed"]


async def test_runner_heartbeat_keeps_lease_alive(queue: JobQueue, resources: Resources) -> None:
    short = JobQueue(queue.db, lease_seconds=1, max_attempts=3)
    handler = _Recorder("slow")
    runner = _runner(resources, short, handler)
    job_id = await short.enqueue("test.job", {})
    task = asyncio.create_task(runner.run_once())
    await asyncio.sleep(2.0)  # longer than the lease; heartbeats must keep it
    assert await short.claim("other-worker") is None
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    doc = await short.get(job_id)
    assert doc is not None and doc["status"] == "queued"  # released on shutdown
    assert doc["attempts"] == 0


async def test_unknown_job_type_fails(queue: JobQueue, resources: Resources) -> None:
    runner = _runner(resources, queue, _Recorder("ok"))
    job_id = await queue.enqueue("test.unknown", {})
    await runner.run_once()
    doc = await queue.get(job_id)
    assert doc is not None and doc["status"] == "failed"
    assert "Unknown job type" in doc["error"]
