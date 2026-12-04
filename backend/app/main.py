from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.router import api_router
from app.config import Settings, get_settings
from app.database import get_session_factory, init_db
from app.models import Project
from app.services.publisher import PublicationService
from app.services.queue import TaskQueue

logger = logging.getLogger(__name__)


def _recover_interrupted_projects(settings: Settings) -> None:
    """Mark projects left in active processing states after an unclean shutdown as failed/retryable."""
    stale_statuses = ("downloading", "analyzing", "transcribing", "rendering")
    db = get_session_factory(settings)()
    try:
        stale = db.scalars(select(Project).where(Project.status.in_(stale_statuses))).all()
        if not stale:
            return
        for proj in stale:
            proj.status = "failed"
            proj.error_message = "Обработка была прервана при перезапуске. Нажмите «Повторить обработку»."
        db.commit()
    finally:
        db.close()


async def _scheduler_loop(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    while True:
        try:
            db = get_session_factory(settings)()
            try:
                PublicationService(db, settings).run_due_jobs()
            finally:
                db.close()
        except Exception:
            logger.exception("Scheduled publication poll failed")
        await asyncio.sleep(settings.scheduler_poll_interval_seconds)


def create_app(
    *,
    settings_override: Settings | None = None,
    enable_scheduler: bool = True,
    static_frontend_dir: Path | None = None,
) -> FastAPI:
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI):
        init_db(settings)
        _recover_interrupted_projects(settings)
        storage_root = settings.storage_path
        fastapi_app.state.settings = settings
        fastapi_app.state.task_queue = TaskQueue(settings)

        scheduler_task: asyncio.Task | None = None
        if enable_scheduler:
            scheduler_task = asyncio.create_task(_scheduler_loop(fastapi_app))
        try:
            yield
        finally:
            if scheduler_task is not None:
                scheduler_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await scheduler_task
            fastapi_app.state.task_queue.shutdown()
            del storage_root

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = settings

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router)
    application.mount("/media", StaticFiles(directory=str(settings.storage_path)), name="media")

    # Optional static UI serving for desktop launcher / single-server deployment
    if static_frontend_dir and static_frontend_dir.exists():
        assets_dir = static_frontend_dir / "assets"
        if assets_dir.exists():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            candidate = static_frontend_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(static_frontend_dir / "index.html"))

    return application


app = create_app()
