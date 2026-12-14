"""Per-user daily job count & monthly video processing minutes quota enforcement."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select

from config.settings import Settings
from core.database import DatabaseManager
from models import UserModel, UserUsageLogModel


class QuotaExceededError(Exception):
    """Raised when a user exceeds their daily job or monthly duration quota."""

    def __init__(self, detail: str, status_code: int = 429) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class QuotaManager:
    """Tracks and enforces per-user daily job and monthly duration quotas."""

    def __init__(self, db: DatabaseManager, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def get_user_quota_status(self, user: UserModel) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        with self.db.session_scope() as session:
            daily_jobs = int(
                session.scalar(
                    select(func.count(UserUsageLogModel.id)).where(
                        UserUsageLogModel.user_id == user.id,
                        UserUsageLogModel.created_at >= day_start,
                    )
                )
                or 0
            )
            monthly_sec = float(
                session.scalar(
                    select(func.coalesce(func.sum(UserUsageLogModel.video_duration_sec), 0.0)).where(
                        UserUsageLogModel.user_id == user.id,
                        UserUsageLogModel.created_at >= month_start,
                    )
                )
                or 0.0
            )
            monthly_cost = float(
                session.scalar(
                    select(func.coalesce(func.sum(UserUsageLogModel.estimated_cost_usd), 0.0)).where(
                        UserUsageLogModel.user_id == user.id,
                        UserUsageLogModel.created_at >= month_start,
                    )
                )
                or 0.0
            )

        monthly_minutes = round(monthly_sec / 60.0, 2)
        daily_limit = max(1, int(self.settings.quota_daily_jobs))
        monthly_limit = max(1.0, float(self.settings.quota_monthly_minutes))
        is_unlimited = user.role == "admin"

        return {
            "user_id": user.id,
            "role": user.role,
            "unlimited": is_unlimited,
            "daily_jobs_used": daily_jobs,
            "daily_jobs_limit": daily_limit,
            "daily_jobs_remaining": None if is_unlimited else max(0, daily_limit - daily_jobs),
            "monthly_minutes_used": monthly_minutes,
            "monthly_minutes_limit": monthly_limit,
            "monthly_minutes_remaining": None
            if is_unlimited
            else round(max(0.0, monthly_limit - monthly_minutes), 2),
            "monthly_estimated_cost_usd": round(monthly_cost, 4),
        }

    def enforce_quota(self, user: UserModel, *, estimated_minutes: float = 0.0) -> dict[str, Any]:
        status = self.get_user_quota_status(user)
        if status["unlimited"]:
            return status

        if status["daily_jobs_used"] >= status["daily_jobs_limit"]:
            raise QuotaExceededError(
                f"Bạn đã dùng hết hạn mức {status['daily_jobs_limit']} lượt dựng trong ngày hôm nay.",
            )
        if (status["monthly_minutes_used"] + max(0.0, estimated_minutes)) > status[
            "monthly_minutes_limit"
        ]:
            raise QuotaExceededError(
                f"Bạn đã vượt hạn mức {status['monthly_minutes_limit']} phút video trong tháng này.",
            )
        return status

    def record_usage(
        self,
        *,
        user_id: int,
        job_id: str,
        action: str,
        video_duration_sec: float,
        estimated_cost_usd: float = 0.0,
    ) -> None:
        with self.db.session_scope() as session:
            session.add(
                UserUsageLogModel(
                    user_id=user_id,
                    job_id=job_id,
                    action=action,
                    video_duration_sec=max(0.0, float(video_duration_sec)),
                    estimated_cost_usd=max(0.0, float(estimated_cost_usd)),
                )
            )
