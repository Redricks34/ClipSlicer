from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_task_queue
from app.config import Settings
from app.database import get_db
from app.models import AppSetting
from app.services.banner_engine import SUPPORTED_EFFECTS
from app.services.ffmpeg_utils import detect_gpu_encoder, get_ffmpeg_bin, get_ffprobe_bin
from app.services.queue import TaskQueue
from app.services.subtitles import SUBTITLE_PRESETS
from app.services.transcriber import WHISPER_AVAILABLE

router = APIRouter(tags=["health"])


@router.get("/health")
def health(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> dict:
    ffmpeg_bin = get_ffmpeg_bin()
    render_row = db.get(AppSetting, "render_device")
    render_device = (render_row.value if render_row and render_row.value else settings.render_device).lower()
    if render_device not in {"cpu", "gpu"}:
        render_device = "cpu"
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "ffmpeg_available": Path(ffmpeg_bin).exists(),
        "ffprobe_available": get_ffprobe_bin() is not None,
        "gpu_encoder": detect_gpu_encoder(),
        "render_device": render_device,
        "whisper_available": WHISPER_AVAILABLE,
        "queue_backend": "redis" if queue.uses_redis else "in_process",
        "database_backend": "sqlite" if settings.is_sqlite else "postgres",
    }


@router.get("/diagnostics")
def diagnostics(
    settings: Settings = Depends(get_app_settings),
    queue: TaskQueue = Depends(get_task_queue),
) -> dict:
    return {
        "ffmpeg_bin": get_ffmpeg_bin(),
        "ffprobe_bin": get_ffprobe_bin(),
        "whisper_available": WHISPER_AVAILABLE,
        "queue_backend": "redis" if queue.uses_redis else "in_process",
        "storage_dir": str(settings.storage_path),
        "crop_modes": [
            {"id": "cinema_blur", "label": "Кино/мультфильм (размытый фон 9:16)"},
            {"id": "cinema_dark", "label": "Кино/мультфильм (тёмный фон 9:16)"},
            {"id": "smart_crop", "label": "Стрим/подкаст (умный 9:16 кроп)"},
        ],
        "subtitle_presets": [
            {"id": k, "label": v.label} for k, v in SUBTITLE_PRESETS.items()
        ],
        "effects": list(SUPPORTED_EFFECTS),
    }
