"""Day 10 D10-T3 Commercial Acceptance Test (End-to-End):
1. Sample Video A -> One-Time Style Learning -> Create 5-file Profile X.
2. Delete Video A and construct fresh instances (simulated server/app restart).
3. Input Video B -> Apply Profile X -> Plan -> Full Render -> 8-point QC Pass -> Auto-Export .mp4 + .qc_report.json.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager
from core.media_tools import resolve_ffmpeg_bin
from core.performance import cleanup_temp_artifacts
from core.quality_control import QualityControlEngine
from core.style_learner import PROFILE_FILENAMES, StyleLearner, load_profile
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor


def _make_synthetic_video(path: Path, *, size: str, color_src: str, freq: int, duration: float) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"{color_src}=size={size}:rate=24:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=44100:duration={duration}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def test_day10_commercial_acceptance_e2e(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "profiles"
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"
    export_dir = tmp_path / "UserDesktopExports"
    assets_dir = tmp_path / "assets"
    for d in (profiles_dir, input_dir, output_dir, export_dir, assets_dir / "bgm", assets_dir / "sfx", assets_dir / "broll", assets_dir / "fonts"):
        d.mkdir(parents=True, exist_ok=True)

    class AcceptanceSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
        anthropic_api_key: str = ""

        @property
        def profiles_dir(self) -> Path:
            return profiles_dir

        @property
        def input_dir(self) -> Path:
            return input_dir

        @property
        def output_dir(self) -> Path:
            return output_dir

        @property
        def assets_dir(self) -> Path:
            return assets_dir

        @property
        def runtime_config_path(self) -> Path:
            return tmp_path / "runtime_config.json"

    settings = AcceptanceSettings()
    ExportManager(settings=settings).set_export_dir(str(export_dir), create_if_missing=True)

    # Step 1: Sample Video A -> One-Time Style Learning -> Profile X
    sample_a = tmp_path / "sample_A.mp4"
    _make_synthetic_video(sample_a, size="640x360", color_src="testsrc", freq=440, duration=3.0)

    analyzer1 = VideoAnalyzer(settings=settings)
    analysis_a = analyzer1.analyze(sample_a, enable_asr=False)
    learner1 = StyleLearner(settings=settings)
    profile_x, saved_dir = learner1.learn_and_save_profile(
        profiles_dir=profiles_dir,
        profile_name="profile_x_commercial",
        analysis_data=analysis_a,
        display_name="Profile X Commercial",
        overwrite=False,
        use_claude=False,
    )
    for fname in PROFILE_FILENAMES:
        assert (saved_dir / fname).is_file()

    # Step 2: Delete sample video A & create completely fresh instances (simulating restart)
    sample_a.unlink()
    assert not sample_a.exists()

    reloaded_profile = load_profile(profiles_dir, "profile_x_commercial")
    assert reloaded_profile.profile_name == profile_x.profile_name

    # Step 3: New Video B -> Plan -> Full Render -> QC Pass -> Auto-Export to local computer folder
    video_b = input_dir / "new_video_B.mp4"
    _make_synthetic_video(video_b, size="640x360", color_src="smptebars", freq=520, duration=3.0)

    analyzer2 = VideoAnalyzer(settings=settings)
    analysis_b = analyzer2.analyze(video_b, enable_asr=False)
    planner2 = EditingPlanner(settings=settings)
    plan_b = planner2.create_plan(
        job_id="e2e_final_01",
        input_video_path=video_b,
        profile=reloaded_profile,
        input_analysis=analysis_b,
        target_aspect_ratio="9:16",
        use_claude=False,
    )
    assert len(plan_b.segments) >= 1

    editor2 = VideoEditor(settings=settings)
    internal_out = output_dir / "video_B_rendered.mp4"
    artifact = editor2.render_full(
        plan=plan_b,
        profile=reloaded_profile,
        output_path=internal_out,
        analysis=analysis_b,
        preview=False,
        keep_subtitle_file=True,
    )
    assert artifact.output_path.is_file()

    qc2 = QualityControlEngine(settings=settings, analyzer=analyzer2)
    qc_report = qc2.inspect(
        artifact.output_path,
        plan=plan_b,
        preview=False,
        subtitle_ass_path=artifact.subtitle_ass_path,
        expected_words=artifact.remapped_words,
        subtitle_rules=reloaded_profile.subtitle_rules,
        expected_duration_sec=artifact.expected_duration_sec,
    )
    assert qc_report.overall_passed is True
    assert qc_report.score == 100.0

    exp_mgr2 = ExportManager(settings=settings)
    exported_mp4, exported_qc = exp_mgr2.export_with_qc_report(
        artifact.output_path, qc_report=qc_report, target_filename="video_B_final.mp4"
    )
    assert exported_mp4.is_file() and exported_mp4.parent == export_dir.resolve()
    assert exported_qc is not None and exported_qc.is_file()
    assert json.loads(exported_qc.read_text(encoding="utf-8"))["overall_passed"] is True

    # Ensure source video B was never modified or deleted and no .tmp files remain
    assert video_b.is_file()
    cleanup_temp_artifacts([output_dir, export_dir])
    assert not any(p.name.endswith(".tmp") for p in export_dir.iterdir())
