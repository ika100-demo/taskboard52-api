"""FastAPI entry point for taskboard52-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.responses import Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import (
    DatabaseUnavailableError,
    PostgresTaskStore,
    database_unavailable_handler,
)
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = structlog.get_logger(__name__)
if tracing_enabled():
    configure_tracing()


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Build the Postgres store from DATABASE_URL, try the schema, close the pool on shutdown."""
    if not os.environ.get("DATABASE_URL"):
        logger.warning("database_url_unset")
    store = PostgresTaskStore.from_env()
    store.try_init_schema()
    application.state.task_store = store
    try:
        yield
    finally:
        store.close()


app = FastAPI(title="taskboard52-api", version=__version__, lifespan=lifespan)
app.add_exception_handler(
    DatabaseUnavailableError,
    database_unavailable_handler,  # type: ignore[arg-type]
)
app.include_router(tasks_router)
app.add_middleware(MetricsMiddleware)
if tracing_enabled():
    FastAPIInstrumentor.instrument_app(app)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness probe — returns 200 as long as the process is responding."""
    return HealthResponse(status="ok")


@app.get("/ready", response_model=HealthResponse)
def ready() -> HealthResponse:
    """Readiness probe — returns 200 when the service is ready to accept traffic."""
    return HealthResponse(status="ready")


@app.get("/ping")
def ping() -> dict[str, str]:
    """Simple ping endpoint."""
    return {"pong": "taskboard52-api"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
