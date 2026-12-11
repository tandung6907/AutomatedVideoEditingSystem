"""Editing Profile management, One-Time Style Learning, Integrity & YAML service."""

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
    list_profiles,
    load_profile,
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
    """Orchestrates 5-file Editing Profile CRUD, One-Time Style Learning, and YAML."""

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

    def list_profiles(self) -> dict[str, Any]:
        profiles = list_profiles(self.settings.profiles_dir)
        return {"count": len(profiles), "profiles": profiles}

    def get_profile_detail(self, profile_name: str) -> dict[str, Any]:
        try:
            profile = load_profile(self.settings.profiles_dir, profile_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc
        return profile.model_dump()

    def create_profile(
        self, payload: CreateProfileRequest, current_user: UserModel
    ) -> dict[str, Any]:
        base_name = Path(payload.base_profile).name if payload.base_profile.strip() else ""
        if base_name and (self.settings.profiles_dir / base_name / "profile.json").exists():
            try:
                base = load_profile(self.settings.profiles_dir, base_name)
                new_profile = base.model_copy(
                    update={
                        "profile_name": payload.profile_name,
                        "display_name": payload.display_name,
                        "default_aspect_ratio": payload.default_aspect_ratio,
                        "description": payload.description or base.description,
                    }
                )
            except ProfileNotFoundError:
                new_profile = EditingProfile(
                    profile_name=payload.profile_name,
                    display_name=payload.display_name,
                    default_aspect_ratio=payload.default_aspect_ratio,
                    description=payload.description,
                )
        else:
            new_profile = EditingProfile(
                profile_name=payload.profile_name,
                display_name=payload.display_name,
                default_aspect_ratio=payload.default_aspect_ratio,
                description=payload.description,
            )

        try:
            saved_dir = save_profile(self.settings.profiles_dir, new_profile, overwrite=False)
        except FileExistsError as exc:
            raise ServiceError(409, str(exc)) from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_create",
                f"Tạo profile '{payload.profile_name}' ({payload.default_aspect_ratio}).",
            )

        return {
            "status": "created",
            "profile_dir": str(saved_dir),
            "profile": new_profile.model_dump(),
        }

    def learn_style_profile(
        self, payload: LearnStyleRequest, current_user: UserModel
    ) -> dict[str, Any]:
        sample_path = self.workspace_service.resolve_video_path(payload.sample_video_path)
        try:
            analysis = self.video_analyzer.analyze(sample_path, enable_asr=payload.enable_asr)
            profile, saved_dir = self.style_learner.learn_and_save_profile(
                profiles_dir=self.settings.profiles_dir,
                profile_name=payload.profile_name,
                analysis_data=analysis,
                display_name=payload.display_name.strip() or None,
                description=payload.description.strip() or None,
                overwrite=payload.overwrite,
                use_claude=payload.use_claude,
            )
            integrity = validate_profile_integrity(self.settings.profiles_dir, profile.profile_name)
        except FileExistsError as exc:
            raise ServiceError(409, str(exc)) from exc
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError(500, f"Lỗi học phong cách: {exc}") from exc

        self.memory_store.record_run(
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

    def check_integrity(self, profile_name: str) -> dict[str, Any]:
        return validate_profile_integrity(self.settings.profiles_dir, profile_name)

    def export_yaml(self, profile_name: str) -> dict[str, Any]:
        try:
            profile = load_profile(self.settings.profiles_dir, profile_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc
        return {
            "profile_name": profile.profile_name,
            "yaml": export_profile_yaml(profile),
        }

    def import_yaml(
        self, payload: ProfileYamlImportRequest, current_user: UserModel
    ) -> dict[str, Any]:
        try:
            profile = import_profile_yaml(payload.yaml_content)
            saved_dir = save_profile(
                self.settings.profiles_dir, profile, overwrite=payload.overwrite
            )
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
                f"Import YAML thành profile '{profile.profile_name}'.",
            )
        return {
            "status": "imported",
            "profile_dir": str(saved_dir),
            "profile": profile.model_dump(mode="json"),
        }
