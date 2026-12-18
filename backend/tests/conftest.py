"""Test fixtures. Every test run uses its own throwaway MongoDB database and Qdrant prefix,
named `ha_copilot_test_<random>`, and deletes only those at the end."""

from __future__ import annotations

import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.audit.chain import Actor
from app.auth.permissions import Role
from app.config import Settings, get_settings
from app.db.mongo import create_mongo_client
from app.db.qdrant import create_qdrant_client
from app.main import create_app
from app.resources import Resources
from app.users import create_user

TEST_PREFIX = "ha_copilot_test_"

# Tests build sample PDFs and DOCX files with the synthetic-dossier writers.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


def _make_test_settings(upload_dir: Path) -> Settings:
    real = get_settings()
    run_id = uuid.uuid4().hex[:10]
    test = real.model_copy(
        update={
            "mongodb_db": f"{TEST_PREFIX}{run_id}",
            "qdrant_prefix": f"{TEST_PREFIX}{run_id}_",
            "embedder": "fake",  # tests never download or run the real models
            "upload_dir": upload_dir,
            "job_lease_seconds": 5,
            "job_retry_base_seconds": 0.05,
            # All test clients share one address; the rate-limit test sets its own limit.
            "login_max_failures": 1000,
        }
    )
    # Hard guard: never run tests against the real database or collections.
    assert test.mongodb_db != real.mongodb_db
    assert test.mongodb_db.startswith(TEST_PREFIX)
    assert test.qdrant_prefix != real.qdrant_prefix
    assert test.qdrant_prefix.startswith(TEST_PREFIX)
    return test


@pytest.fixture(scope="session")
def test_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return _make_test_settings(tmp_path_factory.mktemp("uploads"))


@pytest.fixture(scope="session", autouse=True)
async def _cleanup_test_storage(test_settings: Settings) -> AsyncIterator[None]:
    yield
    mongo = create_mongo_client(test_settings.mongodb_uri)
    try:
        assert test_settings.mongodb_db.startswith(TEST_PREFIX)
        await mongo.drop_database(test_settings.mongodb_db)
    finally:
        await mongo.close()
    qdrant = create_qdrant_client(test_settings.qdrant_url, None)
    try:
        response = await qdrant.get_collections()
        for collection in response.collections:
            if collection.name.startswith(test_settings.qdrant_prefix):
                await qdrant.delete_collection(collection.name)
    finally:
        await qdrant.close()


@pytest.fixture
async def app(test_settings: Settings) -> AsyncIterator[FastAPI]:
    application = create_app(test_settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


# ---- Auth helpers -------------------------------------------------------------------

TEST_PASSWORD = "correct-horse-battery-staple"


@pytest.fixture
def resources(app: FastAPI) -> Resources:
    res: Resources = app.state.resources
    return res


@pytest.fixture
def make_user(resources: Resources) -> Callable[..., Awaitable[dict[str, Any]]]:
    async def _make(role: Role, password: str = TEST_PASSWORD) -> dict[str, Any]:
        email = f"{role.value}-{uuid.uuid4().hex[:8]}@example.test"
        user = await create_user(
            resources,
            Actor.system("test"),
            email=email,
            name=f"Test {role.value}",
            role=role,
            password=password,
        )
        return {"id": str(user["_id"]), "email": email, "password": password, "role": role}

    return _make


async def login(client: httpx.AsyncClient, email: str, password: str) -> str:
    """Sign in on `client` (cookies are kept) and return the CSRF token."""
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token: str = response.json()["csrf_token"]
    return token


ClientFactory = Callable[[Role], Awaitable[tuple[httpx.AsyncClient, str, dict[str, Any]]]]


@pytest.fixture
async def client_for(
    app: FastAPI, make_user: Callable[..., Awaitable[dict[str, Any]]]
) -> AsyncIterator[ClientFactory]:
    """Create a user with `role`, sign in, and return (client, csrf_token, user)."""
    opened: list[httpx.AsyncClient] = []

    async def _client(role: Role) -> tuple[httpx.AsyncClient, str, dict[str, Any]]:
        user = await make_user(role)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        c = httpx.AsyncClient(transport=transport, base_url="http://testserver")
        opened.append(c)
        csrf = await login(c, user["email"], user["password"])
        return c, csrf, user

    yield _client
    for c in opened:
        await c.aclose()
