"""Per-user Persistent Memory preferences, run history, and asset scanning service."""

from __future__ import annotations

from typing import Any

from config.settings import Settings
from core.database import DatabaseManager
from memory.memory_store import MemoryStore
from models import UserModel
from schemas.memory import MemoryPreferenceRequest
from services.exceptions import ServiceError


class MemoryService:
    """Manages isolated per-user persistent preferences, run logs, and local assets."""

    def __init__(self, settings: Settings, db: DatabaseManager) -> None:
        self.settings = settings
        self.db = db

    def store_for_user(self, current_user: UserModel) -> MemoryStore:
        return MemoryStore(
            memory_dir=self.settings.memory_dir / f"user_{current_user.id}",
            assets_dir=self.settings.assets_dir,
        )

    def get_memory(
        self, current_user: UserModel, profile_name: str | None = None
    ) -> dict[str, Any]:
        store = self.store_for_user(current_user)
        return {
            "preferences": store.list_preferences(profile_name=profile_name),
            "runs": store.list_runs(limit=20),
            "assets": store.scan_local_assets(),
        }

    def add_preference(
        self, payload: MemoryPreferenceRequest, current_user: UserModel
    ) -> dict[str, Any]:
        store = self.store_for_user(current_user)
        entry = store.add_preference(
            rule_text=payload.rule_text,
            category=payload.category,
            profile_name=payload.profile_name,
            source=f"user:{current_user.username}",
        )
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "memory_add_pref",
                f"Thêm quy tắc Persistent Memory: '{entry['rule_text'][:80]}'.",
            )
        return {"status": "saved", "preference": entry}

    def delete_preference(self, pref_id: str, current_user: UserModel) -> dict[str, Any]:
        store = self.store_for_user(current_user)
        removed = store.remove_preference(pref_id)
        if not removed:
            raise ServiceError(404, f"Không tìm thấy preference ID={pref_id}.")
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "memory_delete_pref",
                f"Xóa quy tắc Persistent Memory ID={pref_id}.",
            )
        return {"status": "deleted", "id": pref_id}
