"""FastAPI application. Run locally with `uvicorn app.main:app --host 127.0.0.1`."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import (
    audit,
    auth,
    conflicts,
    dashboard,
    documents,
    drafts,
    health,
    jobs,
    letters,
    llm,
    products,
    questions,
    review,
    users,
)
from app.config import Settings, get_settings
from app.errors import install_error_handlers
from app.logging_setup import configure_logging
from app.middleware import RequestIdMiddleware
from app.resources import open_resources, try_initialize_storage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resources = open_resources(settings)
        app.state.resources = resources
        await try_initialize_storage(resources)
        try:
            yield
        finally:
            await resources.close()

    app = FastAPI(
        title="Health Authority Question Response Copilot",
        version="0.1.0",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(audit.router)
    app.include_router(products.router)
    app.include_router(documents.router)
    app.include_router(jobs.router)
    app.include_router(llm.router)
    app.include_router(letters.router)
    app.include_router(questions.router)
    app.include_router(drafts.router)
    app.include_router(conflicts.router)
    app.include_router(review.router)
    app.include_router(dashboard.router)
    return app


def _build_default_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, process="api")
    return create_app(settings)


app = _build_default_app()
