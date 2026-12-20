"""MCP Server exposing video_ai_editor tools to Claude Code (Day 8, mcp v2 & v1 compatible)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from claude_integration.claude_client import ClaudeClient, _redact_api_key
from config.settings import Settings, get_settings
from core.auto_repair import AutoRepairRunner
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager
from core.job_manager import JobManager
from core.quality_control import QualityControlEngine
from core.quick_editor import QuickVideoEditor
from core.style_learner import (
    StyleLearner,
    list_profiles as scan_profiles_dir,
    load_profile,
)
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor
from memory.memory_store import MemoryStore
from schemas.editing import EditingPlan

logger = logging.getLogger(__name__)


def build_mcp_manifest() -> dict[str, list[str]]:
    """Return all registered MCP tool names for architecture inspection."""
    return {
        "tools": [
            "list_editing_profiles",
            "get_editing_profile",
            "analyze_sample_video",
            "learn_style_profile",
            "plan_video_edit",
            "render_video",
            "run_quality_control",
            "configure_export_dir",
            "run_batch_jobs",
            "get_job_status",
            "quick_video_info",
            "quick_edit_video",
            "quick_extract_frames",
        ]
    }


class VideoEditorMCPToolbox:
    """Testable, structured toolbox underlying the MCP Server tools."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.claude_client = ClaudeClient(settings=self.settings)
        self.export_manager = ExportManager(settings=self.settings)
        self.memory_store = MemoryStore(
            memory_dir=self.settings.memory_dir, assets_dir=self.settings.assets_dir
        )
        self.analyzer = VideoAnalyzer(settings=self.settings)
        self.style_learner = StyleLearner(claude_client=self.claude_client, settings=self.settings)
        self.planner = EditingPlanner(claude_client=self.claude_client, settings=self.settings)
        self.editor = VideoEditor(settings=self.settings)
        self.quick_editor = QuickVideoEditor(settings=self.settings)
        self.qc_engine = QualityControlEngine(settings=self.settings, analyzer=self.analyzer)
        self.job_manager = JobManager(
            jobs_dir=self.settings.memory_dir / "jobs",
            output_dir=self.settings.output_dir,
            profiles_dir=self.settings.profiles_dir,
            settings=self.settings,
            export_manager=self.export_manager,
            video_analyzer=self.analyzer,
            editing_planner=self.planner,
            video_editor=self.editor,
            qc_engine=self.qc_engine,
        )

    def _safe_error(self, exc: Exception) -> dict[str, Any]:
        return {
            "status": "error",
            "error_type": type(exc).__name__,
            "detail": _redact_api_key(str(exc), self.settings.anthropic_api_key),
        }

    def list_editing_profiles(self) -> dict[str, Any]:
        try:
            profiles = scan_profiles_dir(self.settings.profiles_dir)
            return {"status": "ok", "count": len(profiles), "profiles": profiles}
        except Exception as exc:
            return self._safe_error(exc)

    def get_editing_profile(self, profile_name: str) -> dict[str, Any]:
        try:
            profile = load_profile(self.settings.profiles_dir, profile_name)
            return {"status": "ok", "profile": profile.model_dump(mode="json")}
        except Exception as exc:
            return self._safe_error(exc)

    def analyze_sample_video(
        self, video_path: str, enable_asr: bool = True, save_report: bool = True
    ) -> dict[str, Any]:
        try:
            path = Path(video_path)
            save_dir = (self.settings.memory_dir / "analyses") if save_report else None
            result = self.analyzer.analyze(path, enable_asr=enable_asr, save_report_dir=save_dir)
            return {"status": "ok", "analysis": result.model_dump(mode="json")}
        except Exception as exc:
            return self._safe_error(exc)

    def learn_style_profile(
        self,
        sample_video_path: str,
        profile_name: str,
        display_name: str = "",
        overwrite: bool = False,
        enable_asr: bool = True,
        use_claude: bool = True,
    ) -> dict[str, Any]:
        try:
            analysis = self.analyzer.analyze(Path(sample_video_path), enable_asr=enable_asr)
            profile, saved_dir = self.style_learner.learn_and_save_profile(
                profiles_dir=self.settings.profiles_dir,
                profile_name=profile_name,
                analysis_data=analysis,
                display_name=display_name.strip() or None,
                overwrite=overwrite,
                use_claude=use_claude,
            )
            return {
                "status": "learned",
                "profile_dir": str(saved_dir),
                "profile": profile.model_dump(mode="json"),
            }
        except Exception as exc:
            return self._safe_error(exc)

    def plan_video_edit(
        self,
        input_video_path: str,
        profile_name: str = "sample_viral_tiktok",
        target_aspect_ratio: str = "9:16",
        enable_asr: bool = True,
        use_claude: bool = True,
    ) -> dict[str, Any]:
        try:
            video_path = Path(input_video_path)
            profile = load_profile(self.settings.profiles_dir, profile_name)
            analysis = self.analyzer.analyze(video_path, enable_asr=enable_asr)
            prefs = self.memory_store.list_preferences(profile_name=profile_name)
            plan = self.planner.create_plan(
                job_id=f"mcp_{video_path.stem[:12]}",
                input_video_path=video_path,
                profile=profile,
                input_analysis=analysis,
                target_aspect_ratio=target_aspect_ratio,  # type: ignore[arg-type]
                user_preferences=prefs,
                use_claude=use_claude,
            )
            return {"status": "planned", "plan": plan.model_dump(mode="json")}
        except Exception as exc:
            return self._safe_error(exc)

    def render_video(
        self,
        plan_json: dict[str, Any],
        output_filename: str = "",
        preview: bool = False,
        auto_export: bool = True,
        auto_repair: bool = True,
    ) -> dict[str, Any]:
        try:
            plan = EditingPlan.model_validate(plan_json)
            profile = load_profile(self.settings.profiles_dir, plan.profile_name)
            input_path = Path(plan.input_video_path)
            analysis = self.analyzer.analyze(input_path, enable_asr=False)
            fname = output_filename.strip() or f"{input_path.stem}__{plan.profile_name}__{plan.job_id}.mp4"
            out_path = self.export_manager.resolve_unique_filepath(self.settings.output_dir, fname)

            if auto_repair:
                runner = AutoRepairRunner(self.editor, self.qc_engine, max_attempts=2)
                outcome = runner.run_with_repair(
                    plan, profile, out_path, analysis=analysis, preview=preview, keep_subtitle_file=True
                )
                artifact = outcome.rendered_artifact
                qc_report = outcome.quality_report
            else:
                artifact = self.editor.render_full(
                    plan, profile, out_path, analysis=analysis, preview=preview, keep_subtitle_file=True
                )
                qc_report = self.qc_engine.inspect(
                    artifact.output_path,
                    plan=plan,
                    preview=preview,
                    subtitle_ass_path=artifact.subtitle_ass_path,
                    expected_words=artifact.remapped_words,
                    subtitle_rules=profile.subtitle_rules,
                )

            exported_path: str | None = None
            qc_exported_path: str | None = None
            if auto_export:
                exp_v, exp_qc = self.export_manager.export_with_qc_report(
                    artifact.output_path, qc_report=qc_report
                )
                exported_path = str(exp_v)
                qc_exported_path = str(exp_qc) if exp_qc else None

            return {
                "status": "rendered",
                "output_path": str(artifact.output_path),
                "exported_path": exported_path,
                "qc_report_path": qc_exported_path,
                "encoder_used": artifact.encoder_used,
                "qc_report": qc_report.model_dump(mode="json"),
            }
        except Exception as exc:
            return self._safe_error(exc)

    def run_quality_control(
        self,
        video_path: str,
        plan_json: dict[str, Any] | None = None,
        preview: bool = False,
        subtitle_ass_path: str = "",
    ) -> dict[str, Any]:
        try:
            plan = EditingPlan.model_validate(plan_json) if plan_json else None
            ass_path = Path(subtitle_ass_path) if subtitle_ass_path.strip() else None
            report = self.qc_engine.inspect(
                Path(video_path),
                plan=plan,
                preview=preview,
                subtitle_ass_path=ass_path,
            )
            return {"status": "ok", "report": report.model_dump(mode="json")}
        except Exception as exc:
            return self._safe_error(exc)

    def configure_export_dir(self, export_dir: str, create_if_missing: bool = True) -> dict[str, Any]:
        try:
            saved = self.export_manager.set_export_dir(export_dir, create_if_missing=create_if_missing)
            return {
                "status": "configured",
                "export_dir": str(saved),
                "writable": self.export_manager.is_dir_writable(saved),
            }
        except Exception as exc:
            return self._safe_error(exc)

    def run_batch_jobs(
        self,
        profile_name: str = "sample_viral_tiktok",
        target_aspect_ratio: str = "9:16",
        preview: bool = False,
        auto_export: bool = True,
    ) -> dict[str, Any]:
        try:
            batch = self.job_manager.run_batch(
                input_dir=self.settings.input_dir,
                profile_name=profile_name,
                target_aspect_ratio=target_aspect_ratio,  # type: ignore[arg-type]
                preview=preview,
                auto_export=auto_export,
            )
            return batch.model_dump(mode="json")
        except Exception as exc:
            return self._safe_error(exc)

    def get_job_status(self, job_id: str = "") -> dict[str, Any]:
        try:
            if job_id.strip():
                cp = self.job_manager.load_job(job_id.strip())
                return {"status": "ok", "job": cp.model_dump(mode="json")}
            jobs = self.job_manager.list_jobs()
            return {"status": "ok", "count": len(jobs), "jobs": [j.model_dump(mode="json") for j in jobs]}
        except Exception as exc:
            return self._safe_error(exc)

    def quick_video_info(self, video_path: str) -> dict[str, Any]:
        try:
            return self.quick_editor.info(video_path)
        except Exception as exc:
            return self._safe_error(exc)

    def quick_edit_video(
        self,
        operation: str,
        input_path: str = "",
        output_path: str = "",
        params: dict[str, Any] | None = None,
        inputs: list[str] | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        try:
            return self.quick_editor.execute(
                operation,
                input_path=input_path,
                output_path=output_path,
                inputs=inputs,
                params=params,
                overwrite=overwrite,
            )
        except Exception as exc:
            return self._safe_error(exc)

    def quick_extract_frames(
        self, video_path: str, output_dir: str = "", fps: float = 1.0
    ) -> dict[str, Any]:
        try:
            target_dir = (
                Path(output_dir)
                if output_dir.strip()
                else (self.settings.output_dir / "frames" / Path(video_path).stem)
            )
            return self.quick_editor.frames(video_path, target_dir, fps=fps)
        except Exception as exc:
            return self._safe_error(exc)


def _instantiate_mcp_server(name: str) -> Any:
    """Instantiate MCPServer (mcp v2.x) with fallback to FastMCP (mcp v1.x)."""
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer(name)
    except ImportError:
        from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

        return FastMCP(name)


def create_mcp_server(toolbox: VideoEditorMCPToolbox | None = None) -> Any:
    """Create and configure the MCP Server registering all video_ai_editor tools."""
    tb = toolbox or VideoEditorMCPToolbox()
    server = _instantiate_mcp_server("video_ai_editor")

    @server.tool(name="list_editing_profiles")
    def list_editing_profiles() -> dict[str, Any]:
        """List all saved 5-file Editing Profiles on disk."""
        return tb.list_editing_profiles()

    @server.tool(name="get_editing_profile")
    def get_editing_profile(profile_name: str) -> dict[str, Any]:
        """Load complete rules of a saved Editing Profile by name."""
        return tb.get_editing_profile(profile_name)

    @server.tool(name="analyze_sample_video")
    def analyze_sample_video(
        video_path: str, enable_asr: bool = True, save_report: bool = True
    ) -> dict[str, Any]:
        """Run 4-part Visual, Editing, Audio, and Subtitle analysis on a video."""
        return tb.analyze_sample_video(video_path, enable_asr=enable_asr, save_report=save_report)

    @server.tool(name="learn_style_profile")
    def learn_style_profile(
        sample_video_path: str,
        profile_name: str,
        display_name: str = "",
        overwrite: bool = False,
        enable_asr: bool = True,
        use_claude: bool = True,
    ) -> dict[str, Any]:
        """One-Time Style Learning: extract reusable editing rules into a 5-file profile."""
        return tb.learn_style_profile(
            sample_video_path=sample_video_path,
            profile_name=profile_name,
            display_name=display_name,
            overwrite=overwrite,
            enable_asr=enable_asr,
            use_claude=use_claude,
        )

    @server.tool(name="plan_video_edit")
    def plan_video_edit(
        input_video_path: str,
        profile_name: str = "sample_viral_tiktok",
        target_aspect_ratio: str = "9:16",
        enable_asr: bool = True,
        use_claude: bool = True,
    ) -> dict[str, Any]:
        """Create an adaptive Hook-Main-Ending EditingPlan for a new input video.

        Without ANTHROPIC_API_KEY (e.g. Claude Pro used through Claude Code) the plan comes from
        the built-in heuristic planner (planner_mode="heuristic_fallback"). The caller may review
        and adjust the returned `plan` JSON (segment order, hook choice, highlight words,
        transitions) and pass it to `render_video` as `plan_json`.
        """
        return tb.plan_video_edit(
            input_video_path=input_video_path,
            profile_name=profile_name,
            target_aspect_ratio=target_aspect_ratio,
            enable_asr=enable_asr,
            use_claude=use_claude,
        )

    @server.tool(name="render_video")
    def render_video(
        plan_json: dict[str, Any],
        output_filename: str = "",
        preview: bool = False,
        auto_export: bool = True,
        auto_repair: bool = True,
    ) -> dict[str, Any]:
        """Render full multi-layer video (subtitles, BGM ducking, color, transitions, B-roll), run QC, and auto-export."""
        return tb.render_video(
            plan_json=plan_json,
            output_filename=output_filename,
            preview=preview,
            auto_export=auto_export,
            auto_repair=auto_repair,
        )

    @server.tool(name="run_quality_control")
    def run_quality_control(
        video_path: str,
        plan_json: dict[str, Any] | None = None,
        preview: bool = False,
        subtitle_ass_path: str = "",
    ) -> dict[str, Any]:
        """Run 8-point Quality Control inspection on a rendered video."""
        return tb.run_quality_control(
            video_path=video_path,
            plan_json=plan_json,
            preview=preview,
            subtitle_ass_path=subtitle_ass_path,
        )

    @server.tool(name="configure_export_dir")
    def configure_export_dir(export_dir: str, create_if_missing: bool = True) -> dict[str, Any]:
        """Set and verify the local computer Auto-Export directory."""
        return tb.configure_export_dir(export_dir, create_if_missing=create_if_missing)

    @server.tool(name="run_batch_jobs")
    def run_batch_jobs(
        profile_name: str = "sample_viral_tiktok",
        target_aspect_ratio: str = "9:16",
        preview: bool = False,
        auto_export: bool = True,
    ) -> dict[str, Any]:
        """Run resumable batch editing across all videos in input/."""
        return tb.run_batch_jobs(
            profile_name=profile_name,
            target_aspect_ratio=target_aspect_ratio,
            preview=preview,
            auto_export=auto_export,
        )

    @server.tool(name="get_job_status")
    def get_job_status(job_id: str = "") -> dict[str, Any]:
        """Inspect status and checkpoints for a specific job or recent jobs."""
        return tb.get_job_status(job_id=job_id)

    @server.tool(name="quick_video_info")
    def quick_video_info(video_path: str) -> dict[str, Any]:
        """Inspect duration, size, video resolution/fps, and audio tracks via FFprobe/PyAV."""
        return tb.quick_video_info(video_path=video_path)

    @server.tool(name="quick_edit_video")
    def quick_edit_video(
        operation: str,
        input_path: str = "",
        output_path: str = "",
        params: dict[str, Any] | None = None,
        inputs: list[str] | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Run a free-form FFmpeg quick-edit operation from the `video-edit` skill.

        Supported `operation` values and `params` keys:
        - `cut`: {"start": 0.0, "end": 10.0}
        - `concat`: pass `inputs=[clip1, clip2, ...]` (no `input_path` needed)
        - `speed`: {"factor": 1.25}
        - `resize`: {"preset": "9:16"|"16:9"|"1:1"|"4:5"|"720p"|"1080p", "width": int, "height": int, "mode": "crop"|"pad"}
        - `text`: {"text": str, "position": "top"|"center"|"bottom", "size": 48, "color": "white", "font": str, "start": float, "end": float}
        - `watermark`: {"image": str, "position": "top-left"|"top-right"|"bottom-left"|"bottom-right", "scale": 0.15, "opacity": 0.8}
        - `music`: {"audio": str, "volume": 0.2}
        - `remove-silence`: {"noise": -30.0, "min_silence": 0.6, "pad": 0.15}
        - `subtitles`: {"srt": str, "size": 22}
        - `compress`: {"crf": 28}
        - `audio`: extract audio track (`.mp3`/`.wav`/`.aac`)
        - `transcribe`: {"lang": "vi"|None, "model": "small"} -> writes `.srt`
        """
        return tb.quick_edit_video(
            operation=operation,
            input_path=input_path,
            output_path=output_path,
            params=params,
            inputs=inputs,
            overwrite=overwrite,
        )

    @server.tool(name="quick_extract_frames")
    def quick_extract_frames(
        video_path: str, output_dir: str = "", fps: float = 1.0
    ) -> dict[str, Any]:
        """Extract preview JPG frames from a video so Claude can visually verify overlays/crops."""
        return tb.quick_extract_frames(video_path=video_path, output_dir=output_dir, fps=fps)

    return server


def main() -> None:
    """Entry point for running the MCP server over stdio."""
    server = create_mcp_server()
    logger.info("Starting video_ai_editor MCP Server (tools=%s)", build_mcp_manifest()["tools"])
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
