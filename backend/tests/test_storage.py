from __future__ import annotations

from typing import Any

import pytest
from qdrant_client import models

from app.config import Settings
from app.db.checks import TRANSACTION_FIX, check_mongo
from app.db.indexes import INDEXES, ensure_indexes
from app.db.mongo import create_mongo_client
from app.db.qdrant import (
    CollectionSpec,
    QdrantConfigError,
    create_qdrant_client,
    ensure_collection,
)


async def test_indexes_are_created_and_idempotent(test_settings: Settings) -> None:
    mongo = create_mongo_client(test_settings.mongodb_uri)
    try:
        db = mongo[test_settings.mongodb_db]
        await ensure_indexes(db)
        await ensure_indexes(db)  # second run must not fail
        info = await db["users"].index_information()
        assert info["email_unique"]["unique"] is True
        names = set(await db.list_collection_names())
        assert set(INDEXES) <= names
    finally:
        await mongo.close()


async def test_qdrant_collection_create_then_exists(test_settings: Settings) -> None:
    client = create_qdrant_client(test_settings.qdrant_url, None)
    spec = CollectionSpec(name=f"{test_settings.qdrant_prefix}probe", dense_dim=384)
    try:
        assert await ensure_collection(client, spec, test_settings.qdrant_prefix) == "created"
        assert await ensure_collection(client, spec, test_settings.qdrant_prefix) == "exists"
        info = await client.get_collection(spec.name)
        assert set(info.payload_schema) == {
            "product_id",
            "document_id",
            "version",
            "position",
            "is_current",
            "doc_type",
            "topic",
            "country",
        }
        assert info.payload_schema["version"].data_type == models.PayloadSchemaType.INTEGER
    finally:
        await client.close()


async def test_qdrant_refuses_names_outside_prefix(test_settings: Settings) -> None:
    client = create_qdrant_client(test_settings.qdrant_url, None)
    try:
        with pytest.raises(ValueError, match="outside prefix"):
            await ensure_collection(
                client,
                CollectionSpec(name="someone_elses", dense_dim=384),
                test_settings.qdrant_prefix,
            )
    finally:
        await client.close()


async def test_qdrant_wrong_layout_is_reported_not_changed(test_settings: Settings) -> None:
    client = create_qdrant_client(test_settings.qdrant_url, None)
    name = f"{test_settings.qdrant_prefix}wrong_layout"
    try:
        await client.create_collection(
            collection_name=name,
            vectors_config={"dense": models.VectorParams(size=8, distance=models.Distance.DOT)},
        )
        with pytest.raises(QdrantConfigError):
            await ensure_collection(
                client, CollectionSpec(name=name, dense_dim=384), test_settings.qdrant_prefix
            )
        info = await client.get_collection(name)
        vectors = info.config.params.vectors
        assert isinstance(vectors, dict)
        assert vectors["dense"].size == 8  # untouched
    finally:
        await client.close()


class _FakeAdmin:
    def __init__(self, hello: dict[str, Any]) -> None:
        self._hello = hello

    async def command(self, name: str) -> dict[str, Any]:
        assert name == "hello"
        return self._hello


class _StandaloneClient:
    admin = _FakeAdmin({"isWritablePrimary": True})

    async def server_info(self) -> dict[str, Any]:
        return {"version": "8.0.4"}

    def start_session(self) -> None:
        raise AssertionError("must not start a transaction on a standalone server")


async def test_check_mongo_reports_standalone_with_fix() -> None:
    result = await check_mongo(_StandaloneClient(), "ha_copilot")  # type: ignore[arg-type]
    assert result["ok"] is False
    assert result["transactions"] is False
    assert result["error"] == TRANSACTION_FIX


def test_groq_limits_come_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_LIMITS_SMALL__REQUESTS_PER_DAY", "250")
    settings = Settings()
    assert settings.groq_limits_small.requests_per_day == 250
    assert settings.groq_limits_small.tokens_per_minute == 8_000
    assert settings.groq_limits_large.requests_per_day == 100
