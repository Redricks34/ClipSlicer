from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Banner(Base):
    __tablename__ = "banners"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="generated")
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    preview_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False, default="video/webm")
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=980)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=170)
    top_margin: Mapped[int] = mapped_column(Integer, nullable=False, default=64)
    placement_x: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    opacity: Mapped[float] = mapped_column(Float, nullable=False, default=0.96)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
