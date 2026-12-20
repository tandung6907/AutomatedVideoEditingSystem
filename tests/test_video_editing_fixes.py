"""Unit tests verifying fixes across core video editing engines."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.audio_engine import AudioEngine
from core.color_broll_engine import ColorBrollEngine
from core.quick_editor import QuickEditError, QuickVideoEditor, esc_filter_path
from core.subtitle_engine import escape_ffmpeg_filter_path
from core.video_editor import VideoEditor
from schemas.profile import AudioRules


def test_filter_path_escaping_handles_commas_semicolons_and_brackets(tmp_path: Path) -> None:
    weird = tmp_path / "clip, final; [v1] 'test'.ass"
    weird.write_text("ok", encoding="utf-8")

    esc_sub = escape_ffmpeg_filter_path(weird)
    esc_qe = esc_filter_path(weird)

    for esc in (esc_sub, esc_qe):
        assert r"\," in esc
        assert r"\;" in esc
        assert r"\[" in esc
        assert r"\]" in esc
        assert r"\'" in esc


def test_audio_engine_normalizes_stereo_and_sfx_adelay_all(tmp_path: Path) -> None:
    bgm = tmp_path / "bgm.mp3"
    sfx = tmp_path / "whoosh.wav"
    bgm.write_bytes(b"00")
    sfx.write_bytes(b"00")

    engine = AudioEngine()
    rules = AudioRules(bgm_enabled=True, bgm_base_volume_db=-16.0)
    plan = engine.build_audio_graph(
        rules,
        voice_label="[a_trans]",
        total_duration_sec=12.0,
        bgm_path=bgm,
        sfx_events=[(0.5, sfx, -8.0)],
    )
    fc = plan.filter_complex
    assert fc.count("channel_layouts=stereo") >= 3
    assert "adelay=500:all=1" in fc
    assert "adelay=500|500" not in fc


def test_broll_overlay_pads_short_clips_with_tpad(tmp_path: Path) -> None:
    broll = tmp_path / "broll_short.mp4"
    broll.write_bytes(b"00")

    engine = ColorBrollEngine()
    res = engine.build_broll_overlays(
        "[v_color]",
        [{"path": broll, "start_sec": 1.0, "duration_sec": 2.5, "query": "city"}],
        target_w=1080,
        target_h=1920,
        fps=30.0,
    )
    joined = ";".join(res.filter_parts)
    assert "tpad=stop_mode=clone:stop_duration=2.500" in joined
    assert "trim=start=0:end=2.500" in joined


def test_video_editor_smart_crop_falls_back_to_center_crop_without_cv2(tmp_path: Path) -> None:
    editor = VideoEditor()
    cw, ch, cx, cy = editor.compute_smart_crop_box(
        tmp_path / "nonexistent.mp4",
        0.0,
        5.0,
        target_w=1080,
        target_h=1920,
        zoom_scale=1.0,
        src_width=1920,
        src_height=1080,
    )
    assert cw % 2 == 0 and ch % 2 == 0
    assert cw == 608 and ch == 1080
    assert 0 <= cx <= 1920 - cw
    assert cy == 0


def test_quick_editor_text_timing_watermark_music_and_crf_validation(tmp_path: Path, monkeypatch) -> None:
    inp = tmp_path / "in.mp4"
    img = tmp_path / "logo.png"
    aud = tmp_path / "track.mp3"
    out = tmp_path / "out.mp4"
    inp.write_bytes(b"00")
    img.write_bytes(b"00")
    aud.write_bytes(b"00")

    qe = QuickVideoEditor()
    captured_cmds: list[list[str]] = []

    monkeypatch.setattr(qe, "_ffmpeg_bin", lambda: "ffmpeg")
    monkeypatch.setattr(qe, "has_audio", lambda _p: True)
    monkeypatch.setattr(qe, "duration", lambda _p: 10.0)
    monkeypatch.setattr(qe, "_summarize_output", lambda p, op, **kw: {"status": "ok", "op": op, **kw})

    def _fake_run(cmd, capture=False, timeout=600):
        captured_cmds.append(cmd)
        return None

    monkeypatch.setattr(qe, "_run", _fake_run)

    # 1. text with start only -> gte(t, ...)
    qe.text(inp, out, text="Xin chào", start=2.0, end=None, overwrite=True)
    assert "enable='gte(t,2.0)'" in " ".join(captured_cmds[-1])

    # 2. text with end only -> lte(t, ...)
    qe.text(inp, out, text="Đoạn đầu", start=None, end=3.5, overwrite=True)
    assert "enable='lte(t,3.5)'" in " ".join(captured_cmds[-1])

    # 3. watermark guards against 0-width scaling
    qe.watermark(inp, out, image_path=img, scale=0.001, opacity=0.5, overwrite=True)
    assert "max(2,trunc(iw*0.02/2)*2)" in " ".join(captured_cmds[-1])

    # 4. music normalizes stereo channel layout
    qe.music(inp, out, audio_path=aud, volume=0.25, overwrite=True)
    assert "channel_layouts=stereo" in " ".join(captured_cmds[-1])

    # 5. compress rejects invalid CRF
    with pytest.raises(QuickEditError, match="crf"):
        qe.compress(inp, out, crf=99, overwrite=True)

    # 6. cut rejects start >= video duration
    with pytest.raises(QuickEditError, match="vượt quá"):
        qe.cut(inp, out, start=15.0, overwrite=True)


def test_editing_planner_trims_minor_word_boundary_overlap_instead_of_dropping() -> None:
    from core.editing_planner import EditingPlanner
    from schemas.analysis import WordTimestamp
    from schemas.editing import EditingPlan, TimelineSegment

    planner = EditingPlanner()
    plan = EditingPlan(
        job_id="j1",
        input_video_path="in.mp4",
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[
            TimelineSegment(segment_id=1, role="hook", start_sec=0.0, end_sec=4.0),
            TimelineSegment(segment_id=2, role="main", start_sec=4.0, end_sec=8.0),
        ],
    )
    # Word straddling the 4.0s boundary causes _protect_word_boundaries to expand both segments
    words = [WordTimestamp(word="tuyệt", start_sec=3.95, end_sec=4.05)]
    validated = planner.validate_plan_timeline(plan, source_duration_sec=10.0, words=words)
    assert len(validated.segments) == 2
    assert validated.segments[0].end_sec <= validated.segments[1].start_sec + 0.001


def test_auto_repair_counts_exact_executed_attempts(tmp_path: Path) -> None:
    from core.auto_repair import AutoRepairRunner
    from core.video_editor import FullRenderArtifact
    from schemas.editing import EditingPlan, TimelineSegment
    from schemas.profile import EditingProfile
    from schemas.quality import QualityCheckItem, QualityReport

    out = tmp_path / "out.mp4"
    out.write_bytes(b"00")
    plan = EditingPlan(
        job_id="j_rep",
        input_video_path="in.mp4",
        profile_name="p",
        target_aspect_ratio="9:16",
        segments=[TimelineSegment(segment_id=1, role="hook", start_sec=0.0, end_sec=3.0)],
    )
    profile = EditingProfile(profile_name="p", display_name="P")

    editor = MagicMock()
    editor.render_full.return_value = FullRenderArtifact(output_path=out)

    # Attempt 1 fails with TWO fixable checks; Attempt 2 passes -> attempts must be 2 (not 3!)
    fail_report = QualityReport(
        output_path=str(out),
        overall_passed=False,
        score=75.0,
        checks=[
            QualityCheckItem(name="subtitle_presence_format", passed=False, detail="overflow"),
            QualityCheckItem(name="audio_loudness_clipping", passed=False, detail="clipping"),
        ],
    )
    pass_report = QualityReport(
        output_path=str(out),
        overall_passed=True,
        score=100.0,
        checks=[
            QualityCheckItem(name="subtitle_presence_format", passed=True, detail="ok"),
            QualityCheckItem(name="audio_loudness_clipping", passed=True, detail="ok"),
        ],
    )
    qc = MagicMock()
    qc.inspect.side_effect = [fail_report, pass_report]

    runner = AutoRepairRunner(editor, qc, max_attempts=2)
    outcome = runner.run_with_repair(plan, profile, out)
    assert outcome.stopped_reason == "passed"
    assert outcome.attempts == 2
    assert len(outcome.applied_fixes) == 2


def test_prompt_parser_vietnamese_accented_text_and_cut_clamping() -> None:
    from core.prompt_parser import parse_prompt_locally

    res = parse_prompt_locally(
        "Chèn chữ Xin chào Việt Nam ở trên màu vàng cỡ chữ 56",
        {"duration_sec": 10.0},
    )
    assert res["mode"] == "execute"
    text_step = next(s for s in res["steps"] if s["operation"] == "text")
    assert text_step["params"]["text"] == "Xin chào Việt Nam"
    assert text_step["params"]["position"] == "top"
    assert text_step["params"]["color"] == "yellow"
    assert text_step["params"]["size"] == 56

    res_cut = parse_prompt_locally(
        "Cắt đoạn từ 2s đến 25s",
        {"duration_sec": 10.0},
    )
    cut_step = next(s for s in res_cut["steps"] if s["operation"] == "cut")
    assert cut_step["params"]["start"] == 2.0
    assert cut_step["params"]["end"] == 10.0


def test_style_learner_rollback_blocks_cross_profile_and_preserves_live_on_corrupt_backup(
    tmp_path: Path,
) -> None:
    from core.style_learner import list_profile_backups, load_profile, rollback_profile, save_profile
    from schemas.profile import EditingProfile

    p1 = EditingProfile(profile_name="alpha", display_name="Alpha v1")
    p2 = EditingProfile(profile_name="beta", display_name="Beta v1")
    save_profile(tmp_path, p1, overwrite=False)
    save_profile(tmp_path, p2, overwrite=False)

    # Create a backup for beta
    save_profile(tmp_path, p2.model_copy(update={"display_name": "Beta v2"}), overwrite=True)
    beta_backups = list_profile_backups(tmp_path, "beta")
    assert beta_backups

    # Cross-profile rollback must be rejected
    with pytest.raises(ValueError, match="không thuộc về profile"):
        rollback_profile(tmp_path, "alpha", beta_backups[0])

    # Corrupt backup must NOT delete the live alpha profile
    bad_backup = tmp_path / "_backups" / "alpha_20260101_000000"
    bad_backup.mkdir(parents=True, exist_ok=True)
    (bad_backup / "profile.json").write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(Exception):
        rollback_profile(tmp_path, "alpha", "alpha_20260101_000000")
    assert load_profile(tmp_path, "alpha").display_name == "Alpha v1"


def test_frontend_timeline_editor_and_cancelled_job_handling() -> None:
    js_path = Path(__file__).resolve().parent.parent / "frontend" / "app.js"
    js_text = js_path.read_text(encoding="utf-8")
    assert "btn-seg-apply" in js_text
    assert "btn-seg-delete" in js_text
    assert 'finalJob.status === "cancelled"' in js_text
    assert "btn-cancel-job" in js_text


