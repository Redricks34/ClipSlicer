from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_task_queue, serialize_clip
from app.config import Settings
from app.database import get_db
from app.models import Clip
from app.schemas import ClipOut, ClipUpdateRequest
from app.services.queue import TaskQueue
from app.worker import handle_task_message

router = APIRouter(prefix="/clips", tags=["clips"])


@router.patch("/{clip_id}", response_model=ClipOut)
def update_clip(
    clip_id: str,
    body: ClipUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ClipOut:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found")

    updates = body.model_dump(exclude_unset=True)
    new_start = updates.get("start_time", clip.start_time)
    new_end = updates.get("end_time", clip.end_time)
    if new_end <= new_start:
        raise HTTPException(status_code=422, detail="end_time must be greater than start_time")

    for field, val in updates.items():
        setattr(clip, field, val)
    db.commit()
    db.refresh(clip)
    return serialize_clip(clip, settings)


@router.post("/{clip_id}/render", response_model=ClipOut)
def rerender_clip(
    clip_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> ClipOut:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found")

    clip.status = "rendering"
    clip.error_message = None
    db.commit()
    db.refresh(clip)

    queue.enqueue(
        "rerender_clip",
        {"clip_id": clip.id},
        inline_handler=lambda msg: handle_task_message(msg, settings, queue),
    )
    return serialize_clip(clip, settings)


@router.get("/{clip_id}/download")
def download_clip(clip_id: str, db: Session = Depends(get_db)) -> FileResponse:
    clip = db.get(Clip, clip_id)
    if clip is None or not clip.output_path:
        raise HTTPException(status_code=404, detail="Rendered clip not found")
    path = Path(clip.output_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Clip video file missing on disk")
    return FileResponse(path=str(path), media_type="video/mp4", filename=f"{clip.id}.mp4")


@router.delete("/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(clip_id: str, db: Session = Depends(get_db)) -> None:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    if clip.output_path:
        Path(clip.output_path).unlink(missing_ok=True)
    if clip.thumbnail_path:
        Path(clip.thumbnail_path).unlink(missing_ok=True)
    db.delete(clip)
    db.commit()
