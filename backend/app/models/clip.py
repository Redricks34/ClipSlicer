from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.social import PublicationJob


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    banner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("banners.id", ondelete="SET NULL"), nullable=True
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hook_text: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    viral_score: Mapped[int] = mapped_column(Integer, nullable=False, default=75)

    block_index: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    block_title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    part_index: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    part_total: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)

    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    crop_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cinema_blur")
    subtitle_preset: Mapped[str] = mapped_column(String(64), nullable=False, default="viral_yellow")

    subtitles_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    hashtags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    output_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped[Project] = relationship("Project", back_populates="clips")
    publications: Mapped[list[PublicationJob]] = relationship(
        "PublicationJob",
        back_populates="clip",
        cascade="all, delete-orphan",
    )
