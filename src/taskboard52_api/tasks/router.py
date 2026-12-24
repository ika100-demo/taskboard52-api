"""HTTP routes for tasks."""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .db import DatabaseUnavailableError
from .models import Task, TaskCreate
from .store import PostgresTaskStore

router = APIRouter(tags=["tasks"])
logger = structlog.get_logger(__name__)


def get_task_store(request: Request) -> PostgresTaskStore:
    store: PostgresTaskStore = request.app.state.task_store
    return store


StoreDep = Annotated[PostgresTaskStore, Depends(get_task_store)]


def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError) -> JSONResponse:
    """Answer 503 with the fixed body; never log the URL or the title."""
    logger.warning("database_unavailable", error_class=type(exc).__name__)
    detail = "Database unavailable. Try again later."
    return JSONResponse(status_code=503, content={"detail": detail})


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: StoreDep) -> Task:
    """Create a task."""
    task = store.add(body.title, body.due_date)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    """List all tasks, oldest first."""
    return store.list()
