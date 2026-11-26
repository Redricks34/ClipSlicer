from __future__ import annotations

from pathlib import Path

from fastapi import Request

from app.config import Settings
from app.models import Banner, Clip, Project
from app.schemas import BannerOut, ClipOut, ProjectOut
from app.services.queue import TaskQueue


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_task_queue(request: Request) -> TaskQueue:
    return request.app.state.task_queue


def to_media_url(file_path: str | None, settings: Settings) -> str | None:
    if not file_path:
        return None
    p = Path(file_path)
    try:
        rel = p.resolve().relative_to(settings.storage_path.resolve())
        return "/media/" + rel.as_posix()
    except ValueError:
        return "/media/" + p.as_posix().lstrip("/")


def serialize_banner(b: Banner, settings: Settings) -> BannerOut:
    return BannerOut(
        id=b.id,
        name=b.name,
        source_type=b.source_type,
        mime_type=b.mime_type,
        width=b.width,
        height=b.height,
        top_margin=b.top_margin,
        placement_x=b.placement_x,
        opacity=b.opacity,
        media_url=to_media_url(b.file_path, settings) or "",
        preview_url=to_media_url(b.preview_path, settings),
        config_json=dict(b.config_json or {}),
        created_at=b.created_at,
    )


def serialize_clip(c: Clip, settings: Settings) -> ClipOut:
    return ClipOut(
        id=c.id,
        project_id=c.project_id,
        banner_id=c.banner_id,
        title=c.title,
        description=c.description,
        hook_text=c.hook_text,
        reason=c.reason,
        viral_score=c.viral_score,
        block_index=c.block_index,
        block_title=c.block_title,
        part_index=c.part_index,
        part_total=c.part_total,
        start_time=c.start_time,
        end_time=c.end_time,
        crop_mode=c.crop_mode,
        subtitle_preset=c.subtitle_preset,
        subtitles_json=list(c.subtitles_json or []),
        hashtags_json=list(c.hashtags_json or []),
        media_url=to_media_url(c.output_path, settings),
        thumbnail_url=to_media_url(c.thumbnail_path, settings),
        status=c.status,
        error_message=c.error_message,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def serialize_project(p: Project, settings: Settings, include_clips: bool = True) -> ProjectOut:
    raw_clips = list(p.clips or [])
    if any(c.block_index is not None for c in raw_clips):
        raw_clips.sort(
            key=lambda c: (
                c.block_index is None,
                c.block_index or 0,
                c.part_index or 0,
                c.start_time,
            )
        )
    clips = [serialize_clip(c, settings) for c in raw_clips] if include_clips else []
    return ProjectOut(
        id=p.id,
        title=p.title,
        source_type=p.source_type,
        source_url=p.source_url,
        duration_sec=p.duration_sec,
        width=p.width,
        height=p.height,
        crop_mode=p.crop_mode,
        subtitle_preset=p.subtitle_preset,
        language=p.language,
        slicing_mode=p.slicing_mode,
        block_duration_sec=p.block_duration_sec,
        part_duration_sec=p.part_duration_sec,
        max_clips=p.max_clips,
        min_clip_sec=p.min_clip_sec,
        max_clip_sec=p.max_clip_sec,
        banner_id=p.banner_id,
        autopilot_enabled=p.autopilot_enabled,
        autopilot_account_ids_json=list(p.autopilot_account_ids_json or []),
        autopilot_interval_hours=p.autopilot_interval_hours,
        status=p.status,
        progress_pct=p.progress_pct,
        stage_message=p.stage_message,
        error_message=p.error_message,
        created_at=p.created_at,
        updated_at=p.updated_at,
        clips=clips,
    )
