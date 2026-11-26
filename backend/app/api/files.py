from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, to_media_url
from app.config import Settings
from app.database import get_db
from app.models import Banner, Clip, Project

router = APIRouter(prefix="/files", tags=["files"])

ALLOWED_CATEGORIES = ("clips", "uploads", "banners", "temp")


class DeleteFilesRequest(BaseModel):
    paths: list[str] = Field(min_length=1)
    delete_db_records: bool = False


def _dir_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _resolve_safe_storage_file(rel_path: str, settings: Settings) -> tuple[str, Path]:
    normalized = rel_path.replace("\\", "/").lstrip("/")
    if not normalized or ".." in Path(normalized).parts:
        raise HTTPException(status_code=400, detail=f"Invalid path: {rel_path}")
    category = normalized.split("/", 1)[0]
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=403, detail=f"Deletion not allowed in category: {category}")

    cat_root = (settings.storage_path / category).resolve()
    target = (settings.storage_path / normalized).resolve()
    try:
        target.relative_to(cat_root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Path escapes allowed storage root") from exc
    if target == cat_root:
        raise HTTPException(status_code=400, detail="Cannot delete root category folder")
    return category, target


@router.get("")
def list_storage_files(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    storage_root = settings.storage_path.resolve()
    projects_by_id = {p.id: p for p in db.scalars(select(Project)).all()}
    projects_by_src = {
        str(Path(p.source_path).resolve()): p
        for p in projects_by_id.values()
        if p.source_path
    }
    clips_by_out = {
        str(Path(c.output_path).resolve()): c
        for c in db.scalars(select(Clip)).all()
        if c.output_path
    }
    banners_by_file = {
        str(Path(b.file_path).resolve()): b
        for b in db.scalars(select(Banner)).all()
        if b.file_path
    }

    items: list[dict] = []
    for category in ALLOWED_CATEGORIES:
        cat_dir = storage_root / category
        if not cat_dir.exists():
            continue
        for fpath in cat_dir.rglob("*"):
            if not fpath.is_file():
                continue
            # Companion files (.ass subtitles / previews) are shown/cleaned with main media
            if category == "clips" and fpath.suffix.lower() in {".ass", ".jpg"}:
                continue
            resolved_str = str(fpath.resolve())
            rel = fpath.resolve().relative_to(storage_root).as_posix()
            stat = fpath.stat()

            project_id: str | None = None
            project_title: str | None = None
            clip_id: str | None = None
            clip_title: str | None = None
            status_label = "ready"
            is_orphan = False

            if category == "clips":
                clip = clips_by_out.get(resolved_str)
                if clip:
                    clip_id = clip.id
                    clip_title = clip.title
                    project_id = clip.project_id
                    proj = projects_by_id.get(clip.project_id)
                    project_title = proj.title if proj else None
                    status_label = clip.status
                else:
                    is_orphan = True
                    status_label = "orphan"
            elif category == "uploads":
                proj = projects_by_src.get(resolved_str)
                if proj:
                    project_id = proj.id
                    project_title = proj.title
                    status_label = proj.status
                else:
                    is_orphan = True
                    status_label = "orphan"
            elif category == "banners":
                banner = banners_by_file.get(resolved_str)
                if banner:
                    clip_title = banner.name
                else:
                    is_orphan = False
            else:
                is_orphan = True
                status_label = "temp"

            items.append(
                {
                    "relative_path": rel,
                    "name": fpath.name,
                    "category": category,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                    "media_url": to_media_url(str(fpath), settings),
                    "project_id": project_id,
                    "project_title": project_title,
                    "clip_id": clip_id,
                    "clip_title": clip_title,
                    "status": status_label,
                    "is_orphan": is_orphan,
                }
            )

    items.sort(key=lambda x: x["modified_at"], reverse=True)
    disk = shutil.disk_usage(storage_root)
    uploads_bytes = _dir_bytes(settings.uploads_dir)
    clips_bytes = _dir_bytes(settings.clips_dir)
    banners_bytes = _dir_bytes(settings.banners_dir)
    temp_bytes = _dir_bytes(settings.temp_dir)
    return {
        "total_bytes": uploads_bytes + clips_bytes + banners_bytes + temp_bytes,
        "free_disk_bytes": disk.free,
        "uploads_bytes": uploads_bytes,
        "clips_bytes": clips_bytes,
        "banners_bytes": banners_bytes,
        "temp_bytes": temp_bytes,
        "items": items,
    }


def _unlink_with_companions(category: str, target: Path) -> int:
    freed = 0
    candidates = [target]
    if category == "clips" and target.suffix.lower() == ".mp4":
        candidates.extend([target.with_suffix(".ass"), target.with_suffix(".jpg")])
    for path in candidates:
        if path.exists() and path.is_file():
            freed += path.stat().st_size
            path.unlink(missing_ok=True)
    if category == "clips" and target.parent.exists():
        try:
            if not any(target.parent.iterdir()):
                target.parent.rmdir()
        except OSError:
            pass
    return freed


@router.post("/delete")
def delete_storage_files(
    body: DeleteFilesRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    deleted_count = 0
    freed_bytes = 0

    for rel_path in body.paths:
        category, target = _resolve_safe_storage_file(rel_path, settings)
        resolved_str = str(target)

        if category == "clips":
            clips = db.scalars(select(Clip).where(Clip.output_path == resolved_str)).all()
            for clip in clips:
                if body.delete_db_records:
                    db.delete(clip)
                else:
                    clip.output_path = None
                    clip.thumbnail_path = None
                    clip.status = "deleted_file"
        elif category == "uploads":
            projects = db.scalars(select(Project).where(Project.source_path == resolved_str)).all()
            for proj in projects:
                proj.source_path = None

        if target.exists():
            freed_bytes += _unlink_with_companions(category, target)
            deleted_count += 1

    db.commit()
    return {"deleted_count": deleted_count, "freed_bytes": freed_bytes}


@router.post("/cleanup-orphans")
def cleanup_orphan_files(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    summary = list_storage_files(db=db, settings=settings)
    orphan_paths = [
        item["relative_path"]
        for item in summary["items"]
        if item["is_orphan"] and item["category"] in {"temp", "clips", "uploads"}
    ]
    if not orphan_paths:
        return {"deleted_count": 0, "freed_bytes": 0}
    return delete_storage_files(
        body=DeleteFilesRequest(paths=orphan_paths, delete_db_records=False),
        db=db,
        settings=settings,
    )
