from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class BannerGenerateRequest(BaseModel):
    name: str = Field(default="VPN Баннер", min_length=1, max_length=120)
    brand_name: str = Field(default="Template", min_length=1, max_length=60)
    headline: str = Field(default="Быстрый VPN без ограничений", max_length=120)
    promo_code: str = Field(default="CLIP30", max_length=32)
    cta_text: str = Field(default="ПОДКЛЮЧИТЬ", max_length=32)
    primary_color: str = "#0F172A"
    secondary_color: str = "#1E1B4B"
    accent_color: str = "#22D3EE"
    text_color: str = "#F8FAFC"
    effect: str = Field(default="shimmer", pattern="^(pulse|shimmer|glow|marquee|bounce)$")
    width: int = Field(default=980, ge=320, le=1080)
    height: int = Field(default=170, ge=80, le=420)
    top_margin: int = Field(default=64, ge=0, le=500)
    opacity: float = Field(default=0.96, ge=0.2, le=1.0)
    duration_sec: float = Field(default=3.0, ge=0.8, le=15.0)
    fps: int = Field(default=20, ge=6, le=30)
    logo_base64: str | None = None


class BannerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    top_margin: int | None = Field(default=None, ge=0, le=500)
    width: int | None = Field(default=None, ge=320, le=1080)
    height: int | None = Field(default=None, ge=80, le=420)
    opacity: float | None = Field(default=None, ge=0.2, le=1.0)


class BannerOut(BaseModel):
    id: str
    name: str
    source_type: str
    mime_type: str
    width: int
    height: int
    top_margin: int
    opacity: float
    media_url: str
    preview_url: str | None
    config_json: dict[str, Any]
    created_at: datetime
