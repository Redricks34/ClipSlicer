from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.clip import ClipOut
from app.services.downloader import validate_url


class ProjectFromUrlRequest(BaseModel):
    title: str = Field(default="", max_length=200)
    source_url: str = Field(min_length=8, max_length=1024)
    crop_mode: str = Field(default="cinema_blur", pattern="^(cinema_blur|cinema_dark|smart_crop)$")
    subtitle_preset: str = "viral_yellow"
    language: str = "auto"
    slicing_mode: str = Field(default="blocks", pattern="^(blocks|single)$")
    block_duration_sec: int = Field(default=180, ge=30, le=600)
    part_duration_sec: int = Field(default=30, ge=5, le=120)
    max_clips: int = Field(default=5, ge=1, le=20)
    min_clip_sec: int = Field(default=15, ge=2, le=120)
    max_clip_sec: int = Field(default=60, ge=4, le=180)
    banner_id: str | None = None
    autopilot_enabled: bool = False
    autopilot_account_ids: list[str] = Field(default_factory=list)
    autopilot_interval_hours: int = Field(default=3, ge=1, le=72)
    auto_start: bool = True

    @field_validator("source_url")
    @classmethod
    def _check_url(cls, v: str) -> str:
        return validate_url(v)


class ProjectOut(BaseModel):
    id: str
    title: str
    source_type: str
    source_url: str | None
    duration_sec: float | None
    width: int | None
    height: int | None
    crop_mode: str
    subtitle_preset: str
    language: str
    slicing_mode: str
    block_duration_sec: int
    part_duration_sec: int
    max_clips: int
    min_clip_sec: int
    max_clip_sec: int
    banner_id: str | None
    autopilot_enabled: bool
    autopilot_account_ids_json: list[str]
    autopilot_interval_hours: int
    status: str
    progress_pct: int
    stage_message: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    clips: list[ClipOut] = Field(default_factory=list)
