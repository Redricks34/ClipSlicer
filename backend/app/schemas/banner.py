from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class BannerLayerIn(BaseModel):
    id: str = Field(default="layer-1", max_length=64)
    name: str = Field(default="Слой", max_length=120)
    image_base64: str | None = None
    image_url: str | None = None
    x_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    y_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    scale_pct: float = Field(default=70.0, ge=10.0, le=150.0)
    opacity: float = Field(default=1.0, ge=0.05, le=1.0)
    animation: str = Field(
        default="float",
        pattern="^(none|float|pulse|spin|swing|slide_in|shake|blink)$",
    )


class BannerGenerateRequest(BaseModel):
    name: str = Field(default="Banner Template", min_length=1, max_length=120)
    brand_name: str = Field(default="Template", max_length=60)
    headline: str = Field(default="Ваш рекламный текст или оффер", max_length=120)
    promo_code: str = Field(default="PROMO30", max_length=32)
    cta_text: str = Field(default="ПЕРЕЙТИ", max_length=32)
    primary_color: str = "#111114"
    secondary_color: str = "#27272A"
    accent_color: str = "#F4F4F5"
    text_color: str = "#FAFAFA"
    effect: str = Field(default="shimmer", pattern="^(pulse|shimmer|glow|marquee|bounce|none)$")
    width: int = Field(default=980, ge=200, le=1080)
    height: int = Field(default=170, ge=60, le=960)
    top_margin: int = Field(default=64, ge=0, le=1860)
    placement_x: int | None = Field(default=None, ge=0, le=880)
    opacity: float = Field(default=0.96, ge=0.1, le=1.0)
    duration_sec: float = Field(default=3.0, ge=0.8, le=15.0)
    fps: int = Field(default=20, ge=6, le=30)
    logo_base64: str | None = None
    show_background: bool = True
    show_cta: bool = True
    border_radius: int = Field(default=28, ge=0, le=80)
    layers: list[BannerLayerIn] = Field(default_factory=list)


class BannerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    top_margin: int | None = Field(default=None, ge=0, le=1860)
    placement_x: int | None = Field(default=None, ge=0, le=880)
    width: int | None = Field(default=None, ge=200, le=1080)
    height: int | None = Field(default=None, ge=60, le=960)
    opacity: float | None = Field(default=None, ge=0.1, le=1.0)


class BannerOut(BaseModel):
    id: str
    name: str
    source_type: str
    mime_type: str
    width: int
    height: int
    top_margin: int
    placement_x: int | None = None
    opacity: float
    media_url: str
    preview_url: str | None
    config_json: dict[str, Any]
    created_at: datetime
