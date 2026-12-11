"""Per-user Rolling 5-item Video Queue & Export History database service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from core.database import DatabaseManager
from models import EditingVideoModel, ExportedVideoModel, MAX_RECENT_VIDEOS, UserModel
from schemas.video import EditingVideoCreateRequest, ExportedVideoCreateRequest


class VideoHistoryService:
    """Manages per-user rolling 5-item editing_videos and exported_videos history tables."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_editing_videos(self, current_user: UserModel) -> dict[str, Any]:
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(EditingVideoModel)
                .where(EditingVideoModel.user_id == current_user.id)
                .order_by(EditingVideoModel.created_at.desc(), EditingVideoModel.id.desc())
                .limit(MAX_RECENT_VIDEOS)
            ).all()
            videos = [row.to_dict() for row in rows]
        return {"max_items": MAX_RECENT_VIDEOS, "count": len(videos), "videos": videos}

    def add_editing_video(
        self, payload: EditingVideoCreateRequest, current_user: UserModel
    ) -> dict[str, Any]:
        with self.db.session_scope() as session:
            entry, evicted = self.db.add_editing_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=payload.title.strip(),
                source_path=payload.source_path.strip(),
                profile_name=payload.profile_name.strip(),
                aspect_ratio=payload.aspect_ratio,
                status=payload.status,
                progress_percent=payload.progress_percent,
                notes=payload.notes.strip(),
            )
            total_stored = (
                session.scalar(
                    select(func.count(EditingVideoModel.id)).where(
                        EditingVideoModel.user_id == current_user.id
                    )
                )
                or 0
            )
            evicted_note = (
                f" | Đã đẩy cũ nhất: {', '.join(item['title'] for item in evicted)}"
                if evicted
                else ""
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_editing_add",
                f"Lưu video đang chỉnh sửa '{entry.title}' ({entry.status}){evicted_note}.",
            )
            video_dict = entry.to_dict()

        return {
            "status": "saved",
            "max_items": MAX_RECENT_VIDEOS,
            "video": video_dict,
            "evicted": evicted,
            "total_stored": total_stored,
        }

    def list_exported_videos(self, current_user: UserModel) -> dict[str, Any]:
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ExportedVideoModel)
                .where(ExportedVideoModel.user_id == current_user.id)
                .order_by(ExportedVideoModel.exported_at.desc(), ExportedVideoModel.id.desc())
                .limit(MAX_RECENT_VIDEOS)
            ).all()
            videos = [row.to_dict() for row in rows]
        return {"max_items": MAX_RECENT_VIDEOS, "count": len(videos), "videos": videos}

    def add_exported_video(
        self, payload: ExportedVideoCreateRequest, current_user: UserModel
    ) -> dict[str, Any]:
        resolved_filename = (
            payload.filename.strip() or Path(payload.output_path.strip()).name or "video.mp4"
        )
        with self.db.session_scope() as session:
            entry, evicted = self.db.add_exported_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=payload.title.strip(),
                output_path=payload.output_path.strip(),
                filename=resolved_filename,
                profile_name=payload.profile_name.strip(),
                aspect_ratio=payload.aspect_ratio,
                size_bytes=payload.size_bytes,
                duration_sec=payload.duration_sec,
                qc_passed=payload.qc_passed,
                qc_score=payload.qc_score,
            )
            total_stored = (
                session.scalar(
                    select(func.count(ExportedVideoModel.id)).where(
                        ExportedVideoModel.user_id == current_user.id
                    )
                )
                or 0
            )
            evicted_note = (
                f" | Đã đẩy cũ nhất: {', '.join(item['title'] for item in evicted)}"
                if evicted
                else ""
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_exported_add",
                f"Lưu video đã xuất '{entry.title}' ({entry.filename}){evicted_note}.",
            )
            video_dict = entry.to_dict()

        return {
            "status": "saved",
            "max_items": MAX_RECENT_VIDEOS,
            "video": video_dict,
            "evicted": evicted,
            "total_stored": total_stored,
        }
