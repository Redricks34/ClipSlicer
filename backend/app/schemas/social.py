from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class OAuthUrlOut(BaseModel):
    platform: str
    auth_url: str


class SocialAccountOut(BaseModel):
    id: str
    platform: str
    account_name: str
    external_id: str
    avatar_url: str | None
    tiktok_publish_mode: str
    expires_at: datetime | None
    created_at: datetime


class SocialAccountUpdateRequest(BaseModel):
    tiktok_publish_mode: str = Field(pattern="^(INBOX_DRAFT|DIRECT_POST)$")


class PublicationRequest(BaseModel):
    clip_id: str
    account_id: str
    title: str | None = None
    description: str = ""
    tags: list[str] | None = None
    privacy_status: str = "public"
    scheduled_at: datetime | None = None
    publish_now: bool = False


class BatchScheduleRequest(BaseModel):
    clip_ids: list[str] = Field(min_length=1)
    account_ids: list[str] = Field(min_length=1)
    start_at: datetime | None = None
    interval_hours: int = Field(default=3, ge=1, le=168)
    interval_minutes: int | None = Field(default=None, ge=1, le=10080)
    block_gap_minutes: int = Field(default=0, ge=0, le=10080)
    privacy_status: str = "public"
    description_template: str = ""


class PublicationUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=4000)
    tags_json: list[str] | None = None
    scheduled_at: datetime | None = None
    queue_order: int | None = Field(default=None, ge=0)


class PublicationReorderRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1)


class PublicationJobOut(BaseModel):
    id: str
    clip_id: str
    account_id: str
    platform: str
    title: str
    description: str
    tags_json: list[str]
    privacy_status: str
    scheduled_at: datetime | None
    status: str
    batch_group_id: str | None = None
    queue_order: int = 0
    attempts: int
    remote_post_id: str | None
    remote_url: str | None
    error_message: str | None
    clip_thumbnail_url: str | None = None
    clip_media_url: str | None = None
    clip_duration_sec: float | None = None
    block_index: int | None = None
    part_index: int | None = None
    part_total: int | None = None
    created_at: datetime
    updated_at: datetime
