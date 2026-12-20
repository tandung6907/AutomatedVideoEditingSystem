"""Per-user AI Assistant, Quick-Edit, and Prompt-to-Video orchestration service."""

from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path
from typing import Any, Callable

from claude_integration.claude_client import ClaudeClientError
from claude_integration.local_cli_bridge import (
    ALLOWED_WEB_AI_OPERATIONS,
    LocalClaudeCLIBridge,
    LocalClaudeCLIError,
)
from config.settings import Settings
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager, ExportManagerError
from core.prompt_parser import parse_prompt_locally
from core.quick_editor import SUPPORTED_OPERATIONS, QuickEditError, QuickVideoEditor
from core.quota import QuotaManager
from core.video_generator import (
    PromptVideoGenerator,
    VideoGeneratorError,
    _slugify,
    build_storyboard_from_prompt,
    is_create_new_video_prompt,
)
from models import UserModel
from schemas.editing import EditingPlan, OneClickEditRequest, OneClickEditResponse
from services.exceptions import ServiceError
from services.workspace_service import ALLOWED_VIDEO_EXTENSIONS, WorkspaceService

logger = logging.getLogger(__name__)


class AIAssistantService:
    """Handles Quick-Edit operations, Claude Pro local CLI / API prompt planning, and Prompt-to-Video."""

    def __init__(
        self,
        *,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        workspace_service: WorkspaceService,
        editing_planner: EditingPlanner,
        quick_editor: QuickVideoEditor,
        local_cli_bridge: LocalClaudeCLIBridge,
        video_generator: PromptVideoGenerator,
        quota_manager: QuotaManager | None = None,
        one_click_callback: Callable[[OneClickEditRequest, UserModel], OneClickEditResponse] | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.workspace_service = workspace_service
        self.editing_planner = editing_planner
        self.quick_editor = quick_editor
        self.local_cli_bridge = local_cli_bridge
        self.video_generator = video_generator
        self.quota_manager = quota_manager or QuotaManager(db=db, settings=settings)
        self._one_click_callback = one_click_callback

    def _list_local_assets(self) -> dict[str, list[str]]:
        assets_dir = self.settings.assets_dir
        bgm_dir = assets_dir / "bgm"
        fonts_dir = assets_dir / "fonts"
        bgm = (
            sorted(
                p.name
                for p in bgm_dir.iterdir()
                if p.is_file() and not p.name.startswith(".")
            )
            if bgm_dir.is_dir()
            else []
        )
        fonts = (
            sorted(
                p.name
                for p in fonts_dir.iterdir()
                if p.is_file() and p.suffix.lower() in (".ttf", ".otf")
            )
            if fonts_dir.is_dir()
            else []
        )
        return {"bgm": bgm, "fonts": fonts}

    def get_ai_status(self) -> dict[str, Any]:
        cli_status = self.local_cli_bridge.get_status()
        api_key = (self.settings.anthropic_api_key or "").strip()
        api_configured = bool(api_key) and api_key != "your_anthropic_api_key_here"
        active_engine = (
            "claude_cli"
            if cli_status.get("ready")
            else ("claude_api" if api_configured else "local_parser")
        )
        return {
            "claude_cli": cli_status,
            "claude_api_configured": api_configured,
            "local_parser_ready": True,
            "active_engine": active_engine,
            "supported_operations": ["info", *SUPPORTED_OPERATIONS, "frames"],
            "assets": self._list_local_assets(),
        }

    def _resolve_quick_params(
        self,
        raw_params: dict[str, Any] | None,
        current_user: UserModel,
        *,
        last_srt: Path | None = None,
    ) -> dict[str, Any]:
        """Resolve asset/media paths inside quick-edit params safely within user/assets scope."""
        params = dict(raw_params or {})
        for key in ("audio", "audio_path"):
            if params.get(key):
                params[key] = str(
                    self.workspace_service.resolve_asset_or_user_file(str(params[key]), current_user)
                )
        for key in ("image", "image_path"):
            if params.get(key):
                params[key] = str(
                    self.workspace_service.resolve_asset_or_user_file(str(params[key]), current_user)
                )
        if params.get("font"):
            params["font"] = str(
                self.workspace_service.resolve_asset_or_user_file(str(params["font"]), current_user)
            )
        srt_val = params.get("srt") or params.get("srt_path")
        if srt_val == "__PREV_SRT__" or (not srt_val and last_srt is not None):
            if last_srt is None:
                raise ServiceError(400, "Chưa có file phụ đề .srt từ bước chép lời trước đó.")
            params["srt"] = str(last_srt)
        elif srt_val:
            params["srt"] = str(
                self.workspace_service.resolve_asset_or_user_file(str(srt_val), current_user)
            )
        return params

    def run_quick_edit(
        self,
        *,
        operation: str,
        video_path: str = "",
        input_paths: list[str] | None = None,
        params: dict[str, Any] | None = None,
        current_user: UserModel,
    ) -> dict[str, Any]:
        op = (operation or "").strip().lower()
        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)

        if op == "info":
            resolved = self.workspace_service.resolve_video_path(video_path, current_user)
            try:
                return self.quick_editor.info(resolved)
            except QuickEditError as exc:
                raise ServiceError(400, str(exc)) from exc

        if op == "frames":
            resolved = self.workspace_service.resolve_video_path(video_path, current_user)
            fps = float((params or {}).get("fps", 1.0))
            frames_dir = user_out / "frames" / resolved.stem
            try:
                res = self.quick_editor.frames(resolved, frames_dir, fps=fps)
            except QuickEditError as exc:
                raise ServiceError(400, str(exc)) from exc
            return {
                "status": "ok",
                "operation": "frames",
                "output_path": str(frames_dir),
                "is_video": False,
                "result": res,
            }

        if op not in SUPPORTED_OPERATIONS:
            raise ServiceError(400, f"Thao tác '{operation}' không được hỗ trợ.")

        resolved_inputs: list[Path] = []
        resolved_primary: Path | None = None
        if op == "concat":
            raw_list = list(input_paths or [])
            if not raw_list:
                raise ServiceError(400, "Thao tác 'concat' cần chọn ít nhất 1 video.")
            resolved_inputs = [
                self.workspace_service.resolve_video_path(item, current_user) for item in raw_list
            ]
            stem = resolved_inputs[0].stem
        else:
            resolved_primary = self.workspace_service.resolve_video_path(video_path, current_user)
            stem = resolved_primary.stem

        safe_params = self._resolve_quick_params(params, current_user)
        ext_map = {"audio": ".mp3", "transcribe": ".srt"}
        ext = ext_map.get(op, (resolved_primary.suffix if resolved_primary else ".mp4") or ".mp4")
        out_path = self.export_manager.resolve_unique_filepath(
            user_out, f"{stem}__{op.replace('-', '_')}{ext}"
        )

        try:
            res = self.quick_editor.execute(
                op,
                input_path=str(resolved_primary) if resolved_primary else "",
                output_path=str(out_path),
                inputs=[str(p) for p in resolved_inputs] if resolved_inputs else None,
                params=safe_params,
                overwrite=False,
            )
        except QuickEditError as exc:
            raise ServiceError(400, str(exc)) from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                f"quick_edit_{op.replace('-', '_')}",
                f"Quick-edit '{op}' -> '{out_path.name}'.",
            )

        return {
            "status": "ok",
            "operation": op,
            "output_path": str(out_path),
            "is_video": ext.lower() in ALLOWED_VIDEO_EXTENSIONS,
            "result": res,
        }

    def _plan_ai_prompt_with_api(
        self,
        *,
        prompt: str,
        video_info: dict[str, Any],
        available_bgm: list[str],
        available_fonts: list[str],
        target_aspect_ratio: str,
    ) -> dict[str, Any] | None:
        """Use configured Anthropic Claude API to plan quick-edit steps if available."""
        claude_client = getattr(self.editing_planner, "claude_client", None) or getattr(
            self.workspace_service, "claude_client", None
        )
        if claude_client is None or not claude_client.is_configured():
            return None

        system_prompt = self.local_cli_bridge._build_system_prompt(
            video_info=video_info,
            available_bgm=available_bgm,
            available_fonts=available_fonts,
            target_aspect_ratio=target_aspect_ratio,
        )
        parsed = claude_client.request_structured_json(system_prompt, prompt, max_tokens=2048, max_retries=2)
        mode = str(parsed.get("mode") or "execute").strip().lower()
        if mode not in ("execute", "clarify"):
            mode = "execute"

        raw_steps = parsed.get("steps") or []
        if not isinstance(raw_steps, list):
            return None

        normalized_steps: list[dict[str, Any]] = []
        for item in raw_steps:
            if not isinstance(item, dict):
                continue
            op = str(item.get("operation") or "").strip().lower()
            if op not in ALLOWED_WEB_AI_OPERATIONS:
                continue
            params = item.get("params") if isinstance(item.get("params"), dict) else {}
            normalized_steps.append({"operation": op, "params": params})

        assumptions = parsed.get("assumptions") or []
        if not isinstance(assumptions, list):
            assumptions = [str(assumptions)]

        return {
            "mode": mode,
            "reply": str(parsed.get("reply") or "").strip() or "Đã lập kế hoạch chỉnh sửa video.",
            "assumptions": [str(a) for a in assumptions if str(a).strip()],
            "steps": normalized_steps,
        }

    def _generate_video_from_prompt(
        self,
        *,
        prompt: str,
        target_aspect_ratio: str,
        profile_name: str,
        preview: bool,
        dry_run: bool,
        current_user: UserModel,
    ) -> dict[str, Any]:
        storyboard = build_storyboard_from_prompt(
            prompt,
            target_aspect_ratio=target_aspect_ratio,
            default_profile=profile_name,
        )
        scenes = storyboard.get("scenes") or []
        planned_steps = [
            {
                "operation": f"scene_{sc['scene_index']}_{sc['role']}",
                "params": {
                    "headline": sc["headline"],
                    "duration_sec": sc["duration_sec"],
                },
            }
            for sc in scenes
        ]

        if dry_run:
            return {
                "status": "planned",
                "mode": "generate_video",
                "planner_engine": "local_generator",
                "reply": (
                    f"Kế hoạch tự tạo video mới '{storyboard['title']}' "
                    f"({len(scenes)} cảnh, {storyboard['total_duration_sec']}s, {storyboard['target_aspect_ratio']})."
                ),
                "assumptions": storyboard.get("assumptions", []),
                "steps": planned_steps,
                "storyboard": storyboard,
            }

        self.quota_manager.enforce_quota(current_user)
        u_in = self.workspace_service.user_input_dir(current_user)
        u_in.mkdir(parents=True, exist_ok=True)
        slug = _slugify(storyboard["title"])
        out_path = self.export_manager.resolve_unique_filepath(u_in, f"ai_video__{slug}.mp4")

        try:
            gen = self.video_generator.generate(
                prompt,
                out_path,
                target_aspect_ratio=target_aspect_ratio,
                profile_name=profile_name,
                preview=preview,
                storyboard_override=storyboard,
            )
        except VideoGeneratorError as exc:
            raise ServiceError(500, str(exc)) from exc

        source_relative_path = f"input/user_{current_user.id}/{out_path.name}"
        plan_obj: EditingPlan = gen["plan"]
        plan_obj = plan_obj.model_copy(update={"input_video_path": source_relative_path})

        final_info: dict[str, Any] | None = None
        try:
            final_info = self.quick_editor.info(out_path)
        except QuickEditError:
            final_info = None

        with self.db.session_scope() as session:
            self.db.add_editing_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"AI Tạo mới: {storyboard['title']}",
                source_path=str(out_path),
                profile_name=str(storyboard.get("profile_name") or profile_name),
                aspect_ratio=str(plan_obj.target_aspect_ratio),
                status="editing",
                progress_percent=100,
                notes=f"Generated from prompt ({len(scenes)} scenes, {gen['duration_sec']}s)",
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "ai_video_generate",
                f"Tạo video mới từ prompt -> '{out_path.name}' ({gen['width']}x{gen['height']}, {gen['duration_sec']}s).",
            )

        executed_steps = [
            {
                "step": idx,
                "operation": f"scene_{sc['scene_index']}_{sc['role']}",
                "result": {
                    "headline": sc["headline"],
                    "duration_sec": sc["duration_sec"],
                },
            }
            for idx, sc in enumerate(scenes, 1)
        ]

        return {
            "status": "completed",
            "mode": "generate_video",
            "planner_engine": "local_generator",
            "reply": (
                f"Đã tự tạo video '{storyboard['title']}' ({len(scenes)} cảnh, "
                f"{gen['duration_sec']}s, {gen['width']}×{gen['height']}) và nạp sẵn vào khung chỉnh sửa!"
            ),
            "assumptions": storyboard.get("assumptions", []),
            "steps_executed": executed_steps,
            "output_path": str(out_path),
            "source_relative_path": source_relative_path,
            "filename": out_path.name,
            "is_video": True,
            "final_info": final_info,
            "srt_path": None,
            "plan": plan_obj.model_dump(mode="json"),
            "storyboard": storyboard,
        }

    def run_ai_prompt_edit(
        self,
        *,
        video_path: str = "",
        prompt: str,
        target_aspect_ratio: str = "9:16",
        profile_name: str = "sample_viral_tiktok",
        preview: bool = False,
        auto_export: bool = False,
        dry_run: bool = False,
        current_user: UserModel,
    ) -> dict[str, Any]:
        cleaned_video = (video_path or "").strip()
        if not cleaned_video or is_create_new_video_prompt(prompt):
            return self._generate_video_from_prompt(
                prompt=prompt,
                target_aspect_ratio=target_aspect_ratio,
                profile_name=profile_name,
                preview=preview,
                dry_run=dry_run,
                current_user=current_user,
            )

        resolved_video = self.workspace_service.resolve_video_path(cleaned_video, current_user)
        try:
            video_info = self.quick_editor.info(resolved_video)
        except QuickEditError as exc:
            raise ServiceError(400, str(exc)) from exc

        assets = self._list_local_assets()
        plan: dict[str, Any] | None = None
        planner_engine = "local_parser"

        # Tier 1: Local Claude Pro CLI (`claude -p`)
        cli_status = self.local_cli_bridge.get_status()
        if cli_status.get("ready"):
            try:
                plan = self.local_cli_bridge.plan_quick_edit(
                    prompt,
                    video_info,
                    available_bgm=assets["bgm"],
                    available_fonts=assets["fonts"],
                    target_aspect_ratio=target_aspect_ratio,
                )
                planner_engine = "claude_cli"
            except LocalClaudeCLIError as exc:
                logger.warning("Claude CLI planning failed, falling back to next engine: %s", exc)

        # Tier 2: Anthropic API (if configured)
        if plan is None:
            try:
                api_plan = self._plan_ai_prompt_with_api(
                    prompt=prompt,
                    video_info=video_info,
                    available_bgm=assets["bgm"],
                    available_fonts=assets["fonts"],
                    target_aspect_ratio=target_aspect_ratio,
                )
                if api_plan is not None:
                    plan = api_plan
                    planner_engine = "claude_api"
            except ClaudeClientError as exc:
                logger.warning("Claude API quick-edit planning failed, falling back locally: %s", exc)

        # Tier 3: Built-in local Vietnamese/English prompt parser (always ready, 0đ cost)
        if plan is None or (not dry_run and (plan.get("mode") == "clarify" or not plan.get("steps"))):
            plan = parse_prompt_locally(
                prompt,
                video_info,
                available_bgm=assets["bgm"],
                target_aspect_ratio=target_aspect_ratio,
                default_profile=profile_name,
            )
            planner_engine = "local_parser"

        if dry_run or plan["mode"] == "clarify":
            return {
                "status": "clarify" if plan["mode"] == "clarify" else "planned",
                "mode": plan["mode"],
                "planner_engine": planner_engine,
                "reply": plan["reply"],
                "assumptions": plan.get("assumptions", []),
                "steps": plan.get("steps", []),
                "style_config": plan.get("style_config"),
                "video_info": video_info,
            }

        # Mode A: Full AI Style Pipeline (Hook-Main-Ending + Subtitles + BGM + Color + QC)
        if plan["mode"] == "style_pipeline":
            if self._one_click_callback is None:
                raise ServiceError(500, "Style pipeline callback is not configured.")
            sc = plan.get("style_config") or {}
            chosen_profile = str(sc.get("profile_name") or profile_name or "sample_viral_tiktok")
            chosen_ratio = str(sc.get("target_aspect_ratio") or target_aspect_ratio or "9:16")
            oc = self._one_click_callback(
                OneClickEditRequest(
                    input_video_path=str(resolved_video),
                    profile_name=chosen_profile,
                    target_aspect_ratio=chosen_ratio,
                    preview=bool(preview or sc.get("preview", False)),
                    auto_export=auto_export,
                    enable_asr=True,
                    use_claude=True,
                    auto_repair=True,
                ),
                current_user,
            )
            rendered_file = Path(oc.render.exported_path or oc.render.output_path)
            final_info: dict[str, Any] | None = None
            try:
                final_info = self.quick_editor.info(rendered_file)
            except QuickEditError:
                final_info = None
            return {
                "status": "completed",
                "mode": "style_pipeline",
                "planner_engine": planner_engine,
                "reply": plan["reply"],
                "assumptions": plan.get("assumptions", []),
                "steps_executed": [
                    {
                        "step": 1,
                        "operation": "style_pipeline",
                        "result": {
                            "profile_name": chosen_profile,
                            "target_aspect_ratio": chosen_ratio,
                            "qc_score": oc.render.qc_score,
                            "qc_passed": oc.render.qc_passed,
                            "duration_sec": oc.render.duration_sec,
                        },
                    }
                ],
                "output_path": str(rendered_file),
                "exported_path": oc.render.exported_path,
                "is_video": True,
                "final_info": final_info,
                "srt_path": None,
                "plan": oc.plan.model_dump(mode="json"),
                "qc_report": oc.render.qc_report,
                "qc_score": oc.render.qc_score,
            }

        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)
        work_dir = user_out / f".tmp_ai_edit_{uuid.uuid4().hex[:8]}"
        work_dir.mkdir(parents=True, exist_ok=True)

        current_media: Path = resolved_video
        last_srt: Path | None = None
        executed_steps: list[dict[str, Any]] = []
        steps = plan["steps"]
        total_steps = len(steps)

        try:
            for idx, step in enumerate(steps, 1):
                op = step["operation"]
                safe_params = self._resolve_quick_params(
                    step.get("params"), current_user, last_srt=last_srt
                )
                is_last = idx == total_steps

                if op == "transcribe":
                    srt_out = self.export_manager.resolve_unique_filepath(
                        user_out, f"{resolved_video.stem}__ai_sub.srt"
                    )
                    step_res = self.quick_editor.execute(
                        "transcribe",
                        input_path=str(current_media),
                        output_path=str(srt_out),
                        params=safe_params,
                    )
                    last_srt = srt_out
                    if is_last:
                        current_media = srt_out
                    executed_steps.append({"step": idx, "operation": op, "result": step_res})
                    continue

                ext = ".mp3" if op == "audio" else (current_media.suffix or ".mp4")
                if is_last:
                    step_out = self.export_manager.resolve_unique_filepath(
                        user_out, f"{resolved_video.stem}__ai_edit{ext}"
                    )
                else:
                    step_out = work_dir / f"step_{idx}_{op.replace('-', '_')}{ext}"

                concat_inputs: list[str] | None = None
                if op == "concat":
                    raw_list = list(safe_params.get("inputs") or safe_params.get("input_paths") or [])
                    concat_inputs = [
                        str(self.workspace_service.resolve_video_path(item, current_user))
                        for item in raw_list
                    ]
                    current_str = str(current_media)
                    if current_str not in concat_inputs:
                        concat_inputs = [current_str, *concat_inputs]
                    if len(concat_inputs) < 2:
                        raise ServiceError(
                            400,
                            "Thao tác 'concat' cần ít nhất 2 video. Hãy nêu rõ các file cần ghép.",
                        )

                step_res = self.quick_editor.execute(
                    op,
                    input_path=str(current_media),
                    output_path=str(step_out),
                    inputs=concat_inputs,
                    params=safe_params,
                )
                current_media = step_out
                executed_steps.append({"step": idx, "operation": op, "result": step_res})
        except QuickEditError as exc:
            raise ServiceError(400, f"Lỗi khi thực thi lệnh AI: {exc}") from exc
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        is_video = current_media.suffix.lower() in ALLOWED_VIDEO_EXTENSIONS
        final_info = None
        if current_media.suffix.lower() != ".srt":
            try:
                final_info = self.quick_editor.info(current_media)
            except QuickEditError:
                final_info = None

        exported_path: str | None = None
        if auto_export and is_video and current_user.role == "admin":
            try:
                exported_file = self.export_manager.export_file_atomic(
                    current_media, target_filename=current_media.name
                )
                exported_path = str(exported_file)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after AI quick-edit: %s", exc)

        with self.db.session_scope() as session:
            if is_video and current_media.is_file():
                dur_val = float((final_info or {}).get("duration_sec") or 0.0)
                ratio_val = target_aspect_ratio or "9:16"
                for st in steps:
                    if st.get("operation") == "resize" and st.get("params", {}).get("preset"):
                        ratio_val = str(st["params"]["preset"])
                self.db.add_exported_video(
                    session,
                    user_id=current_user.id,
                    username=current_user.username,
                    title=f"AI Edit: {resolved_video.stem}",
                    output_path=exported_path or str(current_media),
                    filename=current_media.name,
                    profile_name="ai_prompt",
                    aspect_ratio=ratio_val,
                    size_bytes=current_media.stat().st_size,
                    duration_sec=dur_val,
                    qc_passed=True,
                    qc_score=100.0,
                )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "ai_prompt_edit",
                f"AI prompt edit ({planner_engine}, {len(executed_steps)} bước) -> '{current_media.name}'.",
            )

        return {
            "status": "completed",
            "mode": "quick_edit",
            "planner_engine": planner_engine,
            "reply": plan["reply"],
            "assumptions": plan.get("assumptions", []),
            "steps_executed": executed_steps,
            "output_path": str(current_media),
            "exported_path": exported_path,
            "is_video": is_video,
            "final_info": final_info,
            "srt_path": str(last_srt) if last_srt else None,
        }
