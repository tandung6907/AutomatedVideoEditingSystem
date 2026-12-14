"""Tests for Batch Processor and Checkpoint/Resume JobManager (Day 7)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.export_manager import ExportManager
from core.job_manager import JobManager
from core.media_tools import resolve_ffmpeg_bin


def _make_short_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=20:duration=2.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=2.0",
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
    assert proc.returncode == 0


def test_batch_two_videos_and_checkpoint_resume_skips_completed_stages(
    tmp_path: Path, monkeypatch
) -> None:
    in_dir = tmp_path / "input"
    out_dir = tmp_path / "output"
    jobs_dir = tmp_path / "memory" / "jobs"
    export_dir = tmp_path / "desktop_export"
    in_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)
    export_dir.mkdir(parents=True)

    vid_a = in_dir / "clip_a.mp4"
    vid_b = in_dir / "clip_b.mp4"
    _make_short_mp4(vid_a)
    _make_short_mp4(vid_b)

    class BatchSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
        anthropic_api_key: str = ""
        auto_export_dir: str = str(export_dir)

        @property
        def output_dir(self) -> Path:
            return out_dir

        @property
        def runtime_config_path(self) -> Path:
            return tmp_path / "runtime_config.json"

    settings = BatchSettings()
    ExportManager(settings=settings).set_export_dir(str(export_dir), create_if_missing=True)
    mgr = JobManager(
        jobs_dir=jobs_dir,
        output_dir=out_dir,
        profiles_dir=Path("profiles"),
        settings=settings,
    )

    # Part 1: Run batch across 2 videos
    batch_res = mgr.run_batch(
        input_dir=in_dir,
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        preview=True,
        auto_export=True,
        enable_asr=False,
        use_claude=False,
    )
    assert batch_res.total_videos == 2
    assert batch_res.succeeded == 2
    assert batch_res.failed == 0
    for job in batch_res.jobs:
        assert job.status == "completed"
        assert job.exported_path is not None and Path(job.exported_path).is_file()
        assert Path(job.exported_path).parent == export_dir.resolve()
        assert job.qc_report_path is not None and Path(job.qc_report_path).is_file()

    # Part 2: Simulate interruption after 'plan' stage and resume without re-running analyze/plan
    cp = mgr.create_job(
        input_video_path=vid_a,
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="16:9",
        preview=True,
        auto_export=True,
        job_id="resume_test_01",
    )
    mid_cp = mgr.run_job(cp.job_id, enable_asr=False, use_claude=False, stop_after_stage="plan")
    assert "analyze" in mid_cp.completed_stages
    assert "plan" in mid_cp.completed_stages
    assert "render" not in mid_cp.completed_stages

    analyze_calls = {"count": 0}
    orig_analyze = mgr.video_analyzer.analyze

    def _spy_analyze(*args, **kwargs):
        analyze_calls["count"] += 1
        return orig_analyze(*args, **kwargs)

    monkeypatch.setattr(mgr.video_analyzer, "analyze", _spy_analyze)
    resumed = mgr.resume_job(cp.job_id, enable_asr=False, use_claude=False)
    assert resumed.status == "completed"
    assert analyze_calls["count"] == 0  # Skipped already-completed analyze & plan!
    assert "export" in resumed.completed_stages


def test_batch_isolates_corrupted_video_error(tmp_path: Path) -> None:
    in_dir = tmp_path / "input"
    in_dir.mkdir(parents=True)
    good_vid = in_dir / "good.mp4"
    bad_vid = in_dir / "corrupt.mp4"
    _make_short_mp4(good_vid)
    bad_vid.write_bytes(b"not a real mp4 file")

    class BatchSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
        anthropic_api_key: str = ""

        @property
        def output_dir(self) -> Path:
            return tmp_path / "output"

        @property
        def runtime_config_path(self) -> Path:
            return tmp_path / "runtime_config.json"

    mgr = JobManager(
        jobs_dir=tmp_path / "jobs",
        output_dir=tmp_path / "output",
        profiles_dir=Path("profiles"),
        settings=BatchSettings(),
    )
    batch = mgr.run_batch(in_dir, "sample_viral_tiktok", preview=True, auto_export=False, enable_asr=False, use_claude=False)
    assert batch.total_videos == 2
    assert batch.succeeded == 1
    assert batch.failed == 1
    assert batch.status == "partial_failure"
    failed_job = next(j for j in batch.jobs if j.status == "failed")
    assert failed_job.failed_stage == "analyze"
    assert failed_job.error_message
