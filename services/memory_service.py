"""Persistent Memory preferences, run history, and asset scanning service."""

from __future__ import annotations

from typing import Any

from core.database import DatabaseManager
from memory.memory_store import MemoryStore
from models import UserModel
from schemas.memory import MemoryPreferenceRequest
from services.exceptions import ServiceError


class MemoryService:
    """Manages persistent user preferences, run logs, and local asset suggestions."""

    def __init__(self, db: DatabaseManager, memory_store: MemoryStore) -> None:
        self.db = db
        self.memory_store = memory_store

    def get_memory(self, profile_name: str | None = None) -> dict[str, Any]:
        return {
            "preferences": self.memory_store.list_preferences(profile_name=profile_name),
            "runs": self.memory_store.list_runs(limit=20),
            "assets": self.memory_store.scan_local_assets(),
        }

    def add_preference(
        self, payload: MemoryPreferenceRequest, current_user: UserModel
    ) -> dict[str, Any]:
        entry = self.memory_store.add_preference(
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
        removed = self.memory_store.remove_preference(pref_id)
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
