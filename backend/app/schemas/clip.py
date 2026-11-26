from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ClipUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    hook_text: str | None = Field(default=None, max_length=300)
    start_time: float | None = Field(default=None, ge=0.0)
    end_time: float | None = Field(default=None, gt=0.0)
    crop_mode: str | None = Field(default=None, pattern="^(cinema_blur|cinema_dark|smart_crop)$")
    subtitle_preset: str | None = None
    banner_id: str | None = None
    subtitles_json: list[dict[str, Any]] | None = None
    hashtags_json: list[str] | None = None


class ApplyBlockMetaRequest(BaseModel):
    project_id: str
    block_index: int | None = None
    description: str | None = Field(default=None, max_length=4000)
    hashtags_json: list[str] | None = None


class ClipOut(BaseModel):
    id: str
    project_id: str
    banner_id: str | None
    title: str
    description: str = ""
    hook_text: str
    reason: str
    viral_score: int
    block_index: int | None = None
    block_title: str = ""
    part_index: int | None = None
    part_total: int | None = None
    start_time: float
    end_time: float
    crop_mode: str
    subtitle_preset: str
    subtitles_json: list[dict[str, Any]]
    hashtags_json: list[str]
    media_url: str | None
    thumbnail_url: str | None
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime
