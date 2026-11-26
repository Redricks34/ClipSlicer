from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.clip import Clip


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="upload")
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)

    crop_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cinema_blur")
    subtitle_preset: Mapped[str] = mapped_column(String(64), nullable=False, default="viral_yellow")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    slicing_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="blocks")
    block_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=180)
    part_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    max_clips: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    min_clip_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    max_clip_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    banner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("banners.id", ondelete="SET NULL"), nullable=True
    )

    autopilot_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    autopilot_account_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    autopilot_interval_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stage_message: Mapped[str] = mapped_column(String(255), nullable=False, default="Ожидание запуска")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    clips: Mapped[list[Clip]] = relationship(
        "Clip",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="Clip.viral_score.desc()",
    )
