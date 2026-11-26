from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_task_queue, serialize_clip
from app.config import Settings
from app.database import get_db
from app.models import AppSetting, Banner, Clip, Project
from app.schemas import ClipOut, ClipUpdateRequest
from app.schemas.clip import ApplyBlockMetaRequest
from app.services.queue import TaskQueue
from app.services.tagging import normalize_tag, suggest_clip_tags_grouped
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
        if field == "hashtags_json" and isinstance(val, list):
            val = [t for t in (normalize_tag(str(x)) for x in val) if t]
        setattr(clip, field, val)
    db.commit()
    db.refresh(clip)
    return serialize_clip(clip, settings)


def _get_str_setting(db: Session, key: str, default: str) -> str:
    row = db.get(AppSetting, key)
    return row.value if (row is not None and row.value is not None) else default


def _get_bool_setting(db: Session, key: str, default: bool) -> bool:
    raw = _get_str_setting(db, key, "true" if default else "false").lower().strip()
    return raw in {"1", "true", "yes"}


@router.post("/{clip_id}/suggest-tags")
def suggest_tags_for_clip(
    clip_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    project = db.get(Project, clip.project_id)
    banner_id = clip.banner_id or (project.banner_id if project else None)
    banner = db.get(Banner, banner_id) if banner_id else None

    transcript_text = " ".join(str(s.get("text", "")) for s in (clip.subtitles_json or []))
    return suggest_clip_tags_grouped(
        project_title=project.title if project else "",
        clip_title=clip.title,
        transcript_text=transcript_text,
        base_tags_csv=_get_str_setting(db, "default_base_tags", settings.default_base_tags),
        vpn_promo_tags_csv=_get_str_setting(db, "vpn_promo_tags", settings.vpn_promo_tags),
        banner=banner,
        include_vpn=_get_bool_setting(db, "auto_include_vpn_tag", settings.auto_include_vpn_tag),
    )


@router.post("/apply-block-meta")
def apply_block_metadata(
    body: ApplyBlockMetaRequest,
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Clip).where(Clip.project_id == body.project_id)
    if body.block_index is not None:
        stmt = stmt.where(Clip.block_index == body.block_index)
    clips = db.scalars(stmt).all()
    clean_tags = (
        [t for t in (normalize_tag(str(x)) for x in body.hashtags_json) if t]
        if body.hashtags_json is not None
        else None
    )
    updated = 0
    for c in clips:
        if body.description is not None:
            part_str = f"Часть {c.part_index}/{c.part_total}" if c.part_index and c.part_total else c.title
            c.description = body.description.replace("{part}", part_str)
        if clean_tags is not None:
            c.hashtags_json = list(clean_tags)
        updated += 1
    db.commit()
    return {"updated_count": updated}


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
