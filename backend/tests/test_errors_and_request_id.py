from __future__ import annotations

import json
import logging

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.errors import AppError
from app.logging_setup import JsonFormatter, request_id_var


class _Body(BaseModel):
    name: str


def _add_test_routes(app: FastAPI) -> None:
    @app.get("/test/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/test/app-error")
    async def app_error() -> None:
        raise AppError(409, "duplicate_document", "This file was already uploaded.", {"id": "x"})

    @app.post("/test/validate")
    async def validate(body: _Body) -> dict[str, str]:
        return {"name": body.name}


@pytest.fixture
async def routed_client(app: FastAPI, client: httpx.AsyncClient) -> httpx.AsyncClient:
    _add_test_routes(app)
    return client


def _assert_error_shape(body: dict[str, object], code: str) -> None:
    assert set(body) == {"error"}
    error = body["error"]
    assert isinstance(error, dict)
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert error["request_id"]


async def test_not_found_has_error_shape(client: httpx.AsyncClient) -> None:
    response = await client.get("/nope")
    assert response.status_code == 404
    _assert_error_shape(response.json(), "not_found")
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


async def test_app_error(routed_client: httpx.AsyncClient) -> None:
    response = await routed_client.get("/test/app-error")
    assert response.status_code == 409
    body = response.json()
    _assert_error_shape(body, "duplicate_document")
    assert body["error"]["details"] == {"id": "x"}


async def test_validation_error(routed_client: httpx.AsyncClient) -> None:
    response = await routed_client.post("/test/validate", json={"wrong": 1})
    assert response.status_code == 422
    body = response.json()
    _assert_error_shape(body, "validation_error")
    assert body["error"]["details"][0]["loc"] == ["body", "name"]


async def test_unhandled_error_hides_internals(routed_client: httpx.AsyncClient) -> None:
    response = await routed_client.get("/test/boom")
    assert response.status_code == 500
    body = response.json()
    _assert_error_shape(body, "internal_error")
    assert "secret internal detail" not in response.text


async def test_request_id_is_echoed_when_valid(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live", headers={"x-request-id": "abc-123"})
    assert response.headers["x-request-id"] == "abc-123"


async def test_request_id_is_replaced_when_invalid(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live", headers={"x-request-id": "bad id\n!"})
    assert response.headers["x-request-id"] != "bad id\n!"
    assert len(response.headers["x-request-id"]) == 32


def test_json_log_includes_request_id_and_extras() -> None:
    token = request_id_var.set("req-1")
    try:
        record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello", None, None)
        record.model = "openai/gpt-oss-20b"
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert line["message"] == "hello"
    assert line["request_id"] == "req-1"
    assert line["model"] == "openai/gpt-oss-20b"
    assert line["level"] == "INFO"
