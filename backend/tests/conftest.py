"""Test fixtures. Every test run uses its own throwaway MongoDB database and Qdrant prefix,
named `ha_copilot_test_<random>`, and deletes only those at the end."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from app.config import Settings, get_settings
from app.db.mongo import create_mongo_client
from app.db.qdrant import create_qdrant_client
from app.main import create_app

TEST_PREFIX = "ha_copilot_test_"


def _make_test_settings() -> Settings:
    real = get_settings()
    run_id = uuid.uuid4().hex[:10]
    test = real.model_copy(
        update={
            "mongodb_db": f"{TEST_PREFIX}{run_id}",
            "qdrant_prefix": f"{TEST_PREFIX}{run_id}_",
        }
    )
    # Hard guard: never run tests against the real database or collections.
    assert test.mongodb_db != real.mongodb_db
    assert test.mongodb_db.startswith(TEST_PREFIX)
    assert test.qdrant_prefix != real.qdrant_prefix
    assert test.qdrant_prefix.startswith(TEST_PREFIX)
    return test


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    return _make_test_settings()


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
