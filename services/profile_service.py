"""Per-user Editing Profile management, One-Time Style Learning, Integrity & YAML service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from config.settings import Settings
from core.database import DatabaseManager
from core.style_learner import (
    ProfileNotFoundError,
    StyleLearner,
    export_profile_yaml,
    import_profile_yaml,
    list_profile_backups,
    list_profiles as scan_profiles_dir,
    load_profile,
    rollback_profile,
    save_profile,
    validate_profile_integrity,
)
from core.video_analyzer import VideoAnalyzer
from memory.memory_store import MemoryStore
from models import UserModel
from schemas.profile import (
    CreateProfileRequest,
    EditingProfile,
    LearnStyleRequest,
    ProfileYamlImportRequest,
)
from services.exceptions import ServiceError
from services.workspace_service import WorkspaceService


class ProfileService:
    """Orchestrates shared system templates + per-user private 5-file Editing Profiles."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        workspace_service: WorkspaceService,
        video_analyzer: VideoAnalyzer,
        style_learner: StyleLearner,
        memory_store: MemoryStore,
    ) -> None:
        self.settings = settings
        self.db = db
        self.workspace_service = workspace_service
        self.video_analyzer = video_analyzer
        self.style_learner = style_learner
        self.memory_store = memory_store

    def _resolve_profile_base_dir(self, profile_name: str, current_user: UserModel) -> Path:
        """Return user's personal profile root if present, else shared system profiles_dir."""
        safe_name = Path(profile_name).name
        user_dir = self.workspace_service.user_profiles_dir(current_user)
        if (user_dir / safe_name / "profile.json").exists():
            return user_dir
        if (self.settings.profiles_dir / safe_name / "profile.json").exists():
            return self.settings.profiles_dir
        raise ServiceError(404, f"Không tìm thấy Editing Profile: {safe_name}")

    def load_profile_for_user(self, profile_name: str, current_user: UserModel) -> EditingProfile:
        base_dir = self._resolve_profile_base_dir(profile_name, current_user)
        try:
            return load_profile(base_dir, profile_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc

    def list_profiles(self, current_user: UserModel) -> dict[str, Any]:
        system_profiles = [
            {**item, "scope": "system"}
            for item in scan_profiles_dir(self.settings.profiles_dir)
        ]
        user_dir = self.workspace_service.user_profiles_dir(current_user)
        personal_profiles = [
            {**item, "scope": "personal"}
            for item in scan_profiles_dir(user_dir)
        ]

        by_name: dict[str, dict[str, Any]] = {}
        for item in system_profiles:
            by_name[item["profile_name"]] = item
        for item in personal_profiles:
            by_name[item["profile_name"]] = item

        merged = sorted(by_name.values(), key=lambda p: p["profile_name"].lower())
        return {"count": len(merged), "profiles": merged}

    def get_profile_detail(self, profile_name: str, current_user: UserModel) -> dict[str, Any]:
        return self.load_profile_for_user(profile_name, current_user).model_dump()

    def create_profile(
        self, payload: CreateProfileRequest, current_user: UserModel
    ) -> dict[str, Any]:
        base_name = Path(payload.base_profile).name if payload.base_profile.strip() else ""
        base: EditingProfile | None = None
        if base_name:
            try:
                base = self.load_profile_for_user(base_name, current_user)
            except ServiceError:
                base = None

        if base is not None:
            new_profile = base.model_copy(
                update={
                    "profile_name": payload.profile_name,
                    "display_name": payload.display_name,
                    "default_aspect_ratio": payload.default_aspect_ratio,
                    "description": payload.description or base.description,
                }
            )
        else:
            new_profile = EditingProfile(
                profile_name=payload.profile_name,
                display_name=payload.display_name,
                default_aspect_ratio=payload.default_aspect_ratio,
                description=payload.description,
            )

        target_root = self.workspace_service.user_profiles_dir(current_user)
        try:
            saved_dir = save_profile(target_root, new_profile, overwrite=False)
        except FileExistsError as exc:
            raise ServiceError(409, str(exc)) from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_create",
                f"Tạo profile cá nhân '{payload.profile_name}' ({payload.default_aspect_ratio}).",
            )

        return {
            "status": "created",
            "profile_dir": str(saved_dir),
            "profile": new_profile.model_dump(),
        }

    def learn_style_profile(
        self, payload: LearnStyleRequest, current_user: UserModel
    ) -> dict[str, Any]:
        sample_path = self.workspace_service.resolve_video_path(
            payload.sample_video_path, current_user
        )
        target_root = self.workspace_service.user_profiles_dir(current_user)
        try:
            analysis = self.video_analyzer.analyze(sample_path, enable_asr=payload.enable_asr)
            profile, saved_dir = self.style_learner.learn_and_save_profile(
                profiles_dir=target_root,
                profile_name=payload.profile_name,
                analysis_data=analysis,
                display_name=payload.display_name.strip() or None,
                description=payload.description.strip() or None,
                overwrite=payload.overwrite,
                use_claude=payload.use_claude,
            )
            integrity = validate_profile_integrity(target_root, profile.profile_name)
        except FileExistsError as exc:
            raise ServiceError(409, str(exc)) from exc
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError(500, f"Lỗi học phong cách: {exc}") from exc

        user_mem = MemoryStore(
            memory_dir=self.workspace_service.user_memory_dir(current_user),
            assets_dir=self.settings.assets_dir,
        )
        user_mem.record_run(
            run_type="style_learn",
            profile_name=profile.profile_name,
            input_name=sample_path.name,
            output_path=str(saved_dir),
            aspect_ratio=profile.default_aspect_ratio,
            status="completed",
            metrics={
                "cuts_per_minute_target": profile.pacing.cuts_per_minute_target,
                "style_label": profile.color_grading.style_label,
            },
        )
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_learn",
                f"Học 1 lần từ '{sample_path.name}' -> Profile '{profile.profile_name}' (5 file JSON).",
            )

        return {
            "status": "learned",
            "profile_dir": str(saved_dir),
            "integrity": integrity,
            "profile": profile.model_dump(mode="json"),
            "analysis_summary": {
                "total_scenes": analysis.editing.total_scenes,
                "cuts_per_minute": analysis.editing.cuts_per_minute,
                "color_tone": analysis.visual.color_tone_label,
                "loudness_lufs": analysis.audio.loudness_lufs,
            },
        }

    def check_integrity(self, profile_name: str, current_user: UserModel) -> dict[str, Any]:
        base_dir = self._resolve_profile_base_dir(profile_name, current_user)
        return validate_profile_integrity(base_dir, profile_name)

    def export_yaml(self, profile_name: str, current_user: UserModel) -> dict[str, Any]:
        profile = self.load_profile_for_user(profile_name, current_user)
        return {
            "profile_name": profile.profile_name,
            "yaml": export_profile_yaml(profile),
        }

    def import_yaml(
        self, payload: ProfileYamlImportRequest, current_user: UserModel
    ) -> dict[str, Any]:
        target_root = self.workspace_service.user_profiles_dir(current_user)
        try:
            profile = import_profile_yaml(payload.yaml_content)
            saved_dir = save_profile(target_root, profile, overwrite=payload.overwrite)
        except FileExistsError as exc:
            raise ServiceError(409, str(exc)) from exc
        except Exception as exc:
            raise ServiceError(400, f"YAML không hợp lệ: {exc}") from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_import_yaml",
                f"Import YAML thành profile cá nhân '{profile.profile_name}'.",
            )
        return {
            "status": "imported",
            "profile_dir": str(saved_dir),
            "profile": profile.model_dump(mode="json"),
        }

    def list_backups(self, profile_name: str, current_user: UserModel) -> dict[str, Any]:
        safe_name = Path(profile_name).name
        user_dir = self.workspace_service.user_profiles_dir(current_user)
        backups = list_profile_backups(user_dir, safe_name)
        return {
            "profile_name": safe_name,
            "count": len(backups),
            "backups": backups,
        }

    def rollback_profile_version(
        self, profile_name: str, backup_name: str, current_user: UserModel
    ) -> dict[str, Any]:
        safe_name = Path(profile_name).name
        user_dir = self.workspace_service.user_profiles_dir(current_user)
        try:
            restored_dir = rollback_profile(user_dir, safe_name, backup_name)
            profile = load_profile(user_dir, safe_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc
        except Exception as exc:
            raise ServiceError(400, f"Rollback profile thất bại: {exc}") from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_rollback",
                f"Khôi phục profile '{safe_name}' từ backup '{backup_name}'.",
            )
        return {
            "status": "rolled_back",
            "profile_dir": str(restored_dir),
            "backup_name": Path(backup_name).name,
            "profile": profile.model_dump(mode="json"),
        }
