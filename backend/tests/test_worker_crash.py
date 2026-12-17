"""Killing the worker mid-job loses nothing.

Starts a real worker process, kills it hard (no cleanup) while it is indexing a large
document, then starts a second worker. The second worker must take over the job once the
lease runs out and finish it, leaving exactly one set of chunks and Qdrant points.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from bson import ObjectId

from app.auth.permissions import Role
from app.config import Settings
from app.resources import Resources
from app.search.index import count_document_points
from tests.conftest import ClientFactory
from tests.docs_factory import long_items, make_docx

BACKEND = Path(__file__).resolve().parents[1]
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LEASE_SECONDS = 3


def start_worker(settings: Settings) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "MONGODB_DB": settings.mongodb_db,
        "QDRANT_PREFIX": settings.qdrant_prefix,
        "EMBEDDER": "fake",
        "UPLOAD_DIR": str(settings.upload_dir),
        "JOB_LEASE_SECONDS": str(LEASE_SECONDS),
        "JOB_POLL_SECONDS": "0.2",
        "LOG_LEVEL": "WARNING",
    }
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    return subprocess.Popen(
        [sys.executable, "worker.py"],
        cwd=BACKEND,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )


def stop_worker(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


async def wait_for(predicate, limit_s: float, interval: float = 0.05):  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + limit_s
    while time.monotonic() < deadline:
        value = await predicate()
        if value:
            return value
        await asyncio.sleep(interval)
    raise AssertionError(f"Timed out after {limit_s}s")


async def test_killing_worker_mid_job_loses_nothing(
    client_for: ClientFactory, resources: Resources, test_settings: Settings, tmp_path: Path
) -> None:
    c, csrf, _ = await client_for(Role.COORDINATOR)
    product = await c.post(
        "/api/products", json={"name": "Crash Test Product"}, headers={"x-csrf-token": csrf}
    )
    product_id = product.json()["product"]["id"]
    content = make_docx(tmp_path / "big.docx", long_items(sections=120, paragraphs=40)).read_bytes()
    response = await c.post(
        "/api/documents",
        data={"product_id": product_id, "doc_type": "clinical", "title": "Big dossier part"},
        files={"file": ("big.docx", content, DOCX)},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 201, response.text
    doc_id = response.json()["document"]["id"]
    job_id = response.json()["document"]["job_id"]
    jobs = resources.db["jobs"]

    async def job() -> dict:  # type: ignore[type-arg]
        doc = await jobs.find_one({"_id": ObjectId(job_id)})
        assert doc is not None
        return doc

    # 1. First worker starts indexing; kill it hard part-way through.
    first = start_worker(test_settings)
    try:

        async def mid_indexing() -> dict | None:  # type: ignore[type-arg]
            j = await job()
            p = j["progress"]
            if p["stage"] == "indexing" and 0 < p["done"] < p["total"]:
                return j
            return None

        at_kill = await wait_for(mid_indexing, limit_s=90)
    finally:
        first.kill()  # TerminateProcess / SIGKILL: no cleanup runs
        first.wait(timeout=10)

    state = await job()
    assert state["status"] == "running"  # still leased to the dead worker
    assert state["attempts"] == 1
    total = at_kill["progress"]["total"]
    killed_at = at_kill["progress"]["done"]
    assert 0 < killed_at < total
    doc = await resources.db["documents"].find_one({"_id": ObjectId(doc_id)})
    assert doc is not None and doc["status"] == "processing"

    # 2. A new worker takes over after the lease expires and finishes the job.
    second = start_worker(test_settings)
    try:

        async def finished() -> dict | None:  # type: ignore[type-arg]
            j = await job()
            return j if j["status"] in ("succeeded", "failed") else None

        final = await wait_for(finished, limit_s=120, interval=0.2)
    finally:
        stop_worker(second)

    assert final["status"] == "succeeded", final.get("error")
    assert final["attempts"] == 2
    doc = await resources.db["documents"].find_one({"_id": ObjectId(doc_id)})
    assert doc is not None
    assert doc["status"] == "ready"
    assert doc["chunk_count"] == total

    # 3. Nothing lost, nothing duplicated.
    chunks = await resources.db["chunks"].find({"document_id": doc_id}).to_list(None)
    assert len(chunks) == total
    assert sorted(ch["position"] for ch in chunks) == list(range(total))
    collection = test_settings.qdrant_chunks_collection
    assert await count_document_points(resources.qdrant, collection, doc_id) == total
    processed = await resources.db["audit_events"].count_documents(
        {"entity_id": doc_id, "action": "document.processed"}
    )
    assert processed == 1
    print(f"\nkilled at {killed_at}/{total} chunks indexed; second worker finished all {total}")


async def test_clean_stop_hands_the_job_back(
    client_for: ClientFactory, resources: Resources, test_settings: Settings, tmp_path: Path
) -> None:
    c, csrf, _ = await client_for(Role.COORDINATOR)
    product = await c.post(
        "/api/products", json={"name": "Clean Stop Product"}, headers={"x-csrf-token": csrf}
    )
    product_id = product.json()["product"]["id"]
    content = make_docx(tmp_path / "b2.docx", long_items(sections=120, paragraphs=40)).read_bytes()
    response = await c.post(
        "/api/documents",
        data={"product_id": product_id, "doc_type": "clinical", "title": "Clean stop doc"},
        files={"file": ("b2.docx", content, DOCX)},
        headers={"x-csrf-token": csrf},
    )
    job_id = response.json()["document"]["job_id"]

    async def job() -> dict:  # type: ignore[type-arg]
        doc = await resources.db["jobs"].find_one({"_id": ObjectId(job_id)})
        assert doc is not None
        return doc

    worker = start_worker(test_settings)
    try:

        async def indexing() -> bool:
            return bool((await job())["progress"]["stage"] == "indexing")

        await wait_for(indexing, limit_s=90)
    finally:
        stop_worker(worker)  # CTRL_BREAK / SIGTERM: a clean stop
    assert worker.returncode == 0
    state = await job()
    assert state["status"] in ("queued", "succeeded")
    if state["status"] == "queued":
        assert state["attempts"] == 0  # handed back without using an attempt
        assert state["progress"]["stage"] == "requeued_on_shutdown"


@pytest.fixture(autouse=True)
def _client_unused(client: httpx.AsyncClient) -> None:
    """Ensure the app (and its storage) is initialised for these tests."""
