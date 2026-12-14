"""Tests for Full Multi-Layer Render Pipeline, Multi-Ratio, and Atomic Auto-Export + QC Report."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.export_manager import ExportManager
from core.media_tools import resolve_ffmpeg_bin
from core.quality_control import QualityControlEngine
from core.style_learner import load_profile
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor
from schemas.editing import EditingPlan, TimelineSegment


def _make_sample_assets_and_video(tmp_path: Path) -> tuple[Settings, Path]:
    ffmpeg = resolve_ffmpeg_bin()
    assets = tmp_path / "assets"
    for sub in ("bgm", "sfx", "broll", "fonts"):
        (assets / sub).mkdir(parents=True, exist_ok=True)

    src_video = tmp_path / "input_talk.mp4"
    broll_clip = assets / "broll" / "demo_chart.mp4"
    bgm_wav = assets / "bgm" / "upbeat_clean.wav"
    sfx_wav = assets / "sfx" / "whoosh_impact.wav"

    assert (
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=640x360:rate=24:duration=4.0",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=44100:duration=4.0",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(src_video),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        ).returncode
        == 0
    )
    assert (
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=green:s=320x240:r=24:duration=1.5",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(broll_clip),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        ).returncode
        == 0
    )
    for freq, wav in ((220, bgm_wav), (660, sfx_wav)):
        assert (
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency={freq}:sample_rate=44100:duration=2.0",
                    str(wav),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            ).returncode
            == 0
        )

    export_dir = tmp_path / "desktop_export"
    out_dir = tmp_path / "output"
    runtime_cfg = tmp_path / "runtime_config.json"

    class TestSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"

        @property
        def assets_dir(self) -> Path:
            return assets

        @property
        def output_dir(self) -> Path:
            return out_dir

        @property
        def runtime_config_path(self) -> Path:
            return runtime_cfg

    settings = TestSettings()
    ExportManager(settings=settings).set_export_dir(str(export_dir), create_if_missing=True)
    return settings, src_video


def test_full_render_pipeline_and_atomic_export_with_qc(tmp_path: Path) -> None:
    settings, src_video = _make_sample_assets_and_video(tmp_path)
    profile = load_profile(Path("profiles"), "sample_viral_tiktok")
    editor = VideoEditor(settings=settings)
    qc = QualityControlEngine(settings=settings)
    export_mgr = ExportManager(settings=settings)

    analysis = {
        "audio": {
            "words": [
                {"word": "Bí", "start_sec": 2.2, "end_sec": 2.45},
                {"word": "quyết", "start_sec": 2.46, "end_sec": 2.8},
                {"word": "dựng", "start_sec": 0.2, "end_sec": 0.6},
                {"word": "video", "start_sec": 0.65, "end_sec": 1.1},
            ]
        }
    }
    plan = EditingPlan(
        job_id="full_01",
        input_video_path=str(src_video),
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[
            TimelineSegment(
                segment_id=1,
                role="hook",
                start_sec=2.1,
                end_sec=3.6,
                zoom_scale=1.15,
                transition_in="hard_cut",
                highlight_words=["quyết"],
                text_preview="Bí quyết",
                speech_wps=3.0,
            ),
            TimelineSegment(
                segment_id=2,
                role="main",
                start_sec=0.1,
                end_sec=1.6,
                zoom_scale=1.0,
                transition_in="whip_pan",
                broll_query="chart demo",
                highlight_words=["video"],
                text_preview="dựng video",
                speech_wps=3.2,
            ),
        ],
    )

    out_path = settings.output_dir / "full_preview.mp4"
    artifact = editor.render_full(
        plan,
        profile,
        out_path,
        analysis=analysis,
        preview=True,
        keep_subtitle_file=True,
    )
    assert artifact.output_path.is_file()
    assert artifact.subtitle_ass_path is not None and artifact.subtitle_ass_path.is_file()
    assert artifact.broll_count == 1
    assert artifact.bgm_used is not None

    meta = VideoAnalyzer(settings=settings).probe_metadata(artifact.output_path)
    assert (meta.width, meta.height) == (540, 960)
    assert meta.has_audio is True

    report = qc.inspect(
        artifact.output_path,
        plan=plan,
        preview=True,
        subtitle_ass_path=artifact.subtitle_ass_path,
        expected_words=artifact.remapped_words,
        subtitle_rules=profile.subtitle_rules,
        expected_duration_sec=artifact.expected_duration_sec,
    )
    assert report.overall_passed is True
    assert report.score == 100.0

    # Export atomically twice to verify collision-safe _v2 naming + .qc_report.json
    exp1, qc1 = export_mgr.export_with_qc_report(artifact.output_path, qc_report=report, target_filename="final.mp4")
    exp2, qc2 = export_mgr.export_with_qc_report(artifact.output_path, qc_report=report, target_filename="final.mp4")
    assert exp1.name == "final.mp4" and exp1.is_file()
    assert exp2.name == "final_v2.mp4" and exp2.is_file()
    assert qc1 is not None and qc1.name == "final.qc_report.json" and qc1.is_file()
    assert qc2 is not None and qc2.name == "final_v2.qc_report.json" and qc2.is_file()
    assert json.loads(qc1.read_text(encoding="utf-8"))["overall_passed"] is True

    # Ensure no orphaned .tmp files remain
    leftover_tmp = [p for p in (tmp_path / "desktop_export").iterdir() if p.name.endswith(".tmp")]
    assert leftover_tmp == []
