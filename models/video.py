"""Video ORM models (editing queue & exported history) with rolling 5-item cap."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, ensure_utc, utc_now

MAX_RECENT_VIDEOS = 5


class EditingVideoModel(Base):
    """Tracks recent videos currently being edited (rolling cap of 5)."""

    __tablename__ = "editing_videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    source_path: Mapped[str] = mapped_column(String(500), nullable=False)
    profile_name: Mapped[str] = mapped_column(String(64), nullable=False, default="sample_viral_tiktok")
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="9:16")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="editing")
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize editing video record with ISO-8601 UTC timestamps."""
        created = ensure_utc(self.created_at)
        updated = ensure_utc(self.updated_at)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.username,
            "title": self.title,
            "source_path": self.source_path,
            "profile_name": self.profile_name,
            "aspect_ratio": self.aspect_ratio,
            "status": self.status,
            "progress_percent": self.progress_percent,
            "notes": self.notes,
            "created_at": created.isoformat() if created else "",
            "updated_at": updated.isoformat() if updated else "",
        }


class ExportedVideoModel(Base):
    """Tracks recent exported videos (rolling cap of 5)."""

    __tablename__ = "exported_videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    output_path: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    profile_name: Mapped[str] = mapped_column(String(64), nullable=False, default="sample_viral_tiktok")
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="9:16")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qc_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    qc_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    exported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize exported video record with ISO-8601 UTC timestamp."""
        exported = ensure_utc(self.exported_at)
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.username,
            "title": self.title,
            "output_path": self.output_path,
            "filename": self.filename,
            "profile_name": self.profile_name,
            "aspect_ratio": self.aspect_ratio,
            "size_bytes": self.size_bytes,
            "duration_sec": self.duration_sec,
            "qc_passed": self.qc_passed,
            "qc_score": self.qc_score,
            "exported_at": exported.isoformat() if exported else "",
        }
