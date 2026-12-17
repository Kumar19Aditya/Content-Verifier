from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from app.config import Settings
from app.main import create_app


async def test_live(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_reports_both_databases(
    client: httpx.AsyncClient, test_settings: Settings
) -> None:
    response = await client.get("/health/ready")
    body = response.json()
    assert response.status_code == 200, body
    assert body["status"] == "ready"
    mongo = body["checks"]["mongodb"]
    assert mongo["ok"] is True
    assert mongo["transactions"] is True
    assert mongo["replica_set"]
    assert mongo["database"] == test_settings.mongodb_db
    qdrant = body["checks"]["qdrant"]
    assert qdrant["ok"] is True
    assert set(qdrant["collections"]) == {
        test_settings.qdrant_chunks_collection,
        test_settings.qdrant_precedents_collection,
    }
    assert all(state == "present" for state in qdrant["collections"].values())


@pytest.mark.filterwarnings("ignore:Failed to obtain server version")
async def test_ready_is_503_when_qdrant_unreachable(test_settings: Settings) -> None:
    settings = test_settings.model_copy(update={"qdrant_url": "http://127.0.0.1:1"})
    app: FastAPI = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            response = await client.get("/health/ready")
    body = response.json()
    assert response.status_code == 503
    assert body["status"] == "not_ready"
    assert body["checks"]["mongodb"]["ok"] is True
    assert body["checks"]["qdrant"]["ok"] is False
    assert body["checks"]["qdrant"]["error"]
