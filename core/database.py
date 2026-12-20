"""SQLAlchemy database engine, session lifecycle, and rolling video history manager."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from models import (
    AuditLogModel,
    Base,
    EditingVideoModel,
    ExportedVideoModel,
    MAX_RECENT_VIDEOS,
)


def normalize_database_url(database_url: str) -> str:
    """Normalize Postgres URLs (postgres:// or postgresql://) to use psycopg v3 driver."""
    cleaned = database_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def detect_database_backend(database_url: str) -> str:
    """Return safe database backend name without exposing credentials."""
    lower = normalize_database_url(database_url).lower()
    if lower.startswith("postgresql"):
        return "postgresql"
    if lower.startswith("sqlite"):
        return "sqlite"
    return "other"


class DatabaseManager:
    """Manages SQLAlchemy engine, schema initialization, and session lifecycle."""

    def __init__(self, database_url: str) -> None:
        self.database_url = normalize_database_url(database_url)
        connect_args: dict[str, object] = {}
        engine_kwargs: dict[str, object] = {"future": True}

        if self.database_url.startswith("sqlite:///"):
            connect_args["check_same_thread"] = False
            raw_path = self.database_url[len("sqlite:///") :]
            if raw_path and raw_path != ":memory:":
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        elif not self.database_url.startswith("sqlite"):
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_recycle"] = 300

        self.engine = create_engine(
            self.database_url,
            connect_args=connect_args,
            **engine_kwargs,
        )
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def init_db(self) -> None:
        """Create all registered ORM tables and apply lightweight additive column upgrades."""
        Base.metadata.create_all(self.engine)
        self._ensure_user_columns()

    def _ensure_user_columns(self) -> None:
        """Add new UserModel columns safely if an existing SQLite/Postgres DB lacks them."""
        inspector = inspect(self.engine)
        if "users" not in inspector.get_table_names():
            return
        existing = {col["name"] for col in inspector.get_columns("users")}
        is_pg = not self.database_url.startswith("sqlite")
        dt_type = "TIMESTAMP WITH TIME ZONE" if is_pg else "DATETIME"
        bool_true = "TRUE" if is_pg else "1"
        additions = [
            ("email_verified", f"BOOLEAN NOT NULL DEFAULT {bool_true}"),
            ("email_verified_at", dt_type),
            ("verification_code_hash", "VARCHAR(255)"),
            ("verification_expires_at", dt_type),
            ("terms_accepted", f"BOOLEAN NOT NULL DEFAULT {bool_true}"),
            ("terms_accepted_at", dt_type),
            ("token_version", "INTEGER NOT NULL DEFAULT 1"),
        ]
        with self.engine.begin() as conn:
            for col_name, ddl in additions:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {ddl}"))

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Provide a transactional scope around a series of database operations."""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def log_activity(
        self,
        session: Session,
        user_id: int | None,
        username: str,
        action: str,
        detail: str = "",
    ) -> None:
        """Insert an audit log record in the active session."""
        entry = AuditLogModel(
            user_id=user_id,
            username=username,
            action=action,
            detail=detail,
        )
        session.add(entry)

    def enforce_rolling_limit(
        self,
        session: Session,
        model_cls: type[Any],
        timestamp_col: Any,
        max_items: int = MAX_RECENT_VIDEOS,
        user_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Keep only the newest `max_items` rows, evicting older entries FIFO-style."""
        stmt = select(model_cls)
        if user_id is not None:
            stmt = stmt.where(model_cls.user_id == user_id)
        stmt = stmt.order_by(timestamp_col.desc(), model_cls.id.desc())

        rows = list(session.scalars(stmt).all())
        if len(rows) <= max_items:
            return []

        evicted: list[dict[str, Any]] = []
        for old_row in rows[max_items:]:
            evicted.append({"id": old_row.id, "title": old_row.title})
            session.delete(old_row)
        session.flush()
        return evicted

    def add_editing_video(
        self,
        session: Session,
        *,
        user_id: int | None,
        username: str,
        title: str,
        source_path: str,
        profile_name: str = "sample_viral_tiktok",
        aspect_ratio: str = "9:16",
        status: str = "editing",
        progress_percent: int = 0,
        notes: str = "",
        max_items: int = MAX_RECENT_VIDEOS,
    ) -> tuple[EditingVideoModel, list[dict[str, Any]]]:
        """Add an editing video record and evict the oldest beyond `max_items`."""
        entry = EditingVideoModel(
            user_id=user_id,
            username=username,
            title=title,
            source_path=source_path,
            profile_name=profile_name,
            aspect_ratio=aspect_ratio,
            status=status,
            progress_percent=progress_percent,
            notes=notes,
        )
        session.add(entry)
        session.flush()
        evicted = self.enforce_rolling_limit(
            session,
            EditingVideoModel,
            EditingVideoModel.created_at,
            max_items=max_items,
            user_id=user_id,
        )
        return entry, evicted

    def add_exported_video(
        self,
        session: Session,
        *,
        user_id: int | None,
        username: str,
        title: str,
        output_path: str,
        filename: str,
        profile_name: str = "sample_viral_tiktok",
        aspect_ratio: str = "9:16",
        size_bytes: int = 0,
        duration_sec: float = 0.0,
        qc_passed: bool = True,
        qc_score: float = 100.0,
        max_items: int = MAX_RECENT_VIDEOS,
    ) -> tuple[ExportedVideoModel, list[dict[str, Any]]]:
        """Add an exported video record and evict the oldest beyond `max_items`."""
        entry = ExportedVideoModel(
            user_id=user_id,
            username=username,
            title=title,
            output_path=output_path,
            filename=filename,
            profile_name=profile_name,
            aspect_ratio=aspect_ratio,
            size_bytes=size_bytes,
            duration_sec=duration_sec,
            qc_passed=qc_passed,
            qc_score=qc_score,
        )
        session.add(entry)
        session.flush()
        evicted = self.enforce_rolling_limit(
            session,
            ExportedVideoModel,
            ExportedVideoModel.exported_at,
            max_items=max_items,
            user_id=user_id,
        )
        return entry, evicted

    def dispose(self) -> None:
        """Dispose connection pool and release SQLite file handles."""
        self.engine.dispose()
