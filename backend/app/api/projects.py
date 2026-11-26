from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_app_settings, get_task_queue, serialize_project
from app.config import Settings
from app.database import get_db
from app.models import Project
from app.schemas import ProjectFromUrlRequest, ProjectOut
from app.services.downloader import save_uploaded_video
from app.services.queue import TaskQueue
from app.worker import handle_task_message

router = APIRouter(prefix="/projects", tags=["projects"])


def _enqueue_project(project_id: str, settings: Settings, queue: TaskQueue) -> None:
    queue.enqueue(
        "process_project",
        {"project_id": project_id},
        inline_handler=lambda msg: handle_task_message(msg, settings, queue),
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[ProjectOut]:
    stmt = select(Project).options(selectinload(Project.clips)).order_by(Project.created_at.desc())
    projects = db.scalars(stmt).all()
    return [serialize_project(p, settings) for p in projects]


@router.post("/upload", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project_upload(
    file: UploadFile = File(...),
    title: str = Form(""),
    crop_mode: str = Form("cinema_blur"),
    subtitle_preset: str = Form("viral_yellow"),
    language: str = Form("auto"),
    slicing_mode: str = Form("blocks"),
    block_duration_sec: int = Form(180),
    part_duration_sec: int = Form(30),
    max_clips: int = Form(5),
    min_clip_sec: int = Form(15),
    max_clip_sec: int = Form(60),
    banner_id: str | None = Form(None),
    autopilot_enabled: bool = Form(False),
    autopilot_account_ids: str = Form(""),
    autopilot_interval_hours: int = Form(3),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> ProjectOut:
    if slicing_mode not in {"blocks", "single"}:
        raise HTTPException(status_code=422, detail="slicing_mode must be 'blocks' or 'single'")
    try:
        saved = save_uploaded_video(file.file, file.filename or "video.mp4", settings.uploads_dir)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    acc_ids = [a.strip() for a in autopilot_account_ids.split(",") if a.strip()]
    project = Project(
        id=str(uuid.uuid4()),
        title=(title.strip() or saved.title)[:190],
        source_type="upload",
        source_path=str(saved.file_path),
        crop_mode=crop_mode,
        subtitle_preset=subtitle_preset,
        language=language,
        slicing_mode=slicing_mode,
        block_duration_sec=max(30, min(600, block_duration_sec)),
        part_duration_sec=max(5, min(120, part_duration_sec)),
        max_clips=max_clips,
        min_clip_sec=min_clip_sec,
        max_clip_sec=max_clip_sec,
        banner_id=banner_id or None,
        autopilot_enabled=autopilot_enabled,
        autopilot_account_ids_json=acc_ids,
        autopilot_interval_hours=autopilot_interval_hours,
        status="queued",
        progress_pct=5,
        stage_message="В очереди на обработку",
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    _enqueue_project(project.id, settings, queue)
    return serialize_project(project, settings, include_clips=False)


@router.post("/from-url", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project_from_url(
    body: ProjectFromUrlRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> ProjectOut:
    project = Project(
        id=str(uuid.uuid4()),
        title=(body.title.strip() or "Видео по ссылке")[:190],
        source_type="url",
        source_url=body.source_url,
        crop_mode=body.crop_mode,
        subtitle_preset=body.subtitle_preset,
        language=body.language,
        slicing_mode=body.slicing_mode,
        block_duration_sec=body.block_duration_sec,
        part_duration_sec=body.part_duration_sec,
        max_clips=body.max_clips,
        min_clip_sec=body.min_clip_sec,
        max_clip_sec=body.max_clip_sec,
        banner_id=body.banner_id,
        autopilot_enabled=body.autopilot_enabled,
        autopilot_account_ids_json=list(body.autopilot_account_ids),
        autopilot_interval_hours=body.autopilot_interval_hours,
        status="queued" if body.auto_start else "created",
        progress_pct=5 if body.auto_start else 0,
        stage_message="В очереди на скачивание" if body.auto_start else "Создан",
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    if body.auto_start:
        _enqueue_project(project.id, settings, queue)

    return serialize_project(project, settings, include_clips=False)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ProjectOut:
    stmt = select(Project).options(selectinload(Project.clips)).where(Project.id == project_id)
    project = db.scalar(stmt)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return serialize_project(project, settings)


@router.post("/{project_id}/start", response_model=ProjectOut)
def start_project(
    project_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> ProjectOut:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    project.status = "queued"
    project.progress_pct = 5
    project.stage_message = "Повторно поставлен в очередь"
    project.error_message = None
    db.commit()
    _enqueue_project(project.id, settings, queue)
    return serialize_project(project, settings)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> None:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    source_path = Path(project.source_path) if project.source_path else None
    db.delete(project)
    db.commit()
    shutil.rmtree(settings.clips_dir / project_id, ignore_errors=True)
    if source_path and source_path.exists():
        other_ref = db.scalar(
            select(Project.id)
            .where(Project.source_path == str(source_path), Project.id != project_id)
            .limit(1)
        )
        if other_ref is None:
            try:
                source_path.resolve().relative_to(settings.uploads_dir.resolve())
                source_path.unlink(missing_ok=True)
            except ValueError:
                pass


@router.get("/{project_id}/events")
async def project_events(
    project_id: str,
    db: Session = Depends(get_db),
    queue: TaskQueue = Depends(get_task_queue),
) -> StreamingResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    initial_payload = {
        "project_id": project.id,
        "status": project.status,
        "progress_pct": project.progress_pct,
        "stage_message": project.stage_message,
        "error_message": project.error_message,
    }

    async def event_stream():
        yield f"data: {json.dumps(initial_payload, ensure_ascii=False)}\n\n"
        if initial_payload["status"] in {"completed", "failed"}:
            return
        async for ev in queue.subscribe_progress(project_id):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            if ev.get("status") in {"completed", "failed"}:
                break
            await asyncio.sleep(0)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
