"""Tests for ClaudeClient hardening (retry, redaction, usage) and Safe Auto-Repair loop."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from claude_integration.claude_client import ClaudeClient, ClaudeClientError
from config.settings import Settings
from core.auto_repair import AutoRepairRunner
from core.style_learner import load_profile
from core.video_editor import FullRenderArtifact
from schemas.editing import EditingPlan, TimelineSegment
from schemas.quality import QualityCheckItem, QualityReport


def test_claude_client_retry_usage_tracking_and_key_redaction(monkeypatch) -> None:
    monkeypatch.setattr("claude_integration.claude_client.time.sleep", lambda _s: None)
    secret_key = "sk-ant-secret-key-999999999"

    class _RateLimitError(RuntimeError):
        status_code = 429

    calls = {"n": 0}

    class _FakeMessages:
        def create(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise _RateLimitError(f"Rate limit for {secret_key}")
            return SimpleNamespace(
                content=[SimpleNamespace(text='```json\n{"ok": true, "mode": "test"}\n```')],
                usage=SimpleNamespace(input_tokens=120, output_tokens=45),
            )

    client = ClaudeClient(
        settings=Settings(anthropic_api_key=secret_key),
        client_factory=lambda **_kw: SimpleNamespace(messages=_FakeMessages()),
    )
    res = client.request_structured_json("sys", "user", max_retries=3)
    assert res == {"ok": True, "mode": "test"}
    assert calls["n"] == 2

    summary = client.get_usage_summary()
    assert summary["requests"] == 1
    assert summary["input_tokens"] == 120
    assert summary["output_tokens"] == 45

    # Now verify API key is redacted when all retries fail
    class _AlwaysFailMessages:
        def create(self, **kwargs):
            raise RuntimeError(f"Auth failure with token {secret_key}")

    bad_client = ClaudeClient(
        settings=Settings(anthropic_api_key=secret_key),
        client_factory=lambda **_kw: SimpleNamespace(messages=_AlwaysFailMessages()),
    )
    with pytest.raises(ClaudeClientError) as exc_info:
        bad_client.request_structured_json("sys", "user", max_retries=2)
    assert secret_key not in str(exc_info.value)
    assert "[REDACTED_API_KEY]" in str(exc_info.value)


def test_auto_repair_fixes_subtitle_audio_and_sync_within_two_retries(tmp_path: Path) -> None:
    profile = load_profile(Path("profiles"), "sample_viral_tiktok")
    plan = EditingPlan(
        job_id="repair_01",
        input_video_path=str(tmp_path / "in.mp4"),
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[TimelineSegment(segment_id=1, role="hook", start_sec=0.0, end_sec=2.0)],
    )
    out_mp4 = tmp_path / "out.mp4"
    out_mp4.write_bytes(b"mp4")

    recorded_overrides = []

    class _FakeEditor:
        def render_full(self, *, plan, profile, output_path, analysis=None, preview=False, overrides=None, bgm_path=None, keep_subtitle_file=True):
            recorded_overrides.append(overrides)
            return FullRenderArtifact(output_path=out_mp4, subtitle_ass_path=None, remapped_words=[])

    inspect_calls = {"n": 0}

    class _FakeQC:
        def inspect(self, *args, **kwargs):
            inspect_calls["n"] += 1
            if inspect_calls["n"] == 1:
                return QualityReport(
                    output_path=str(out_mp4),
                    overall_passed=False,
                    score=62.5,
                    checks=[
                        QualityCheckItem(name="subtitle_presence_format", passed=False, detail="overflow"),
                        QualityCheckItem(name="audio_loudness_clipping", passed=False, detail="clipping"),
                        QualityCheckItem(name="voice_subtitle_sync", passed=False, detail="drift 250ms"),
                    ],
                    metrics={"sync_drift_sec": 0.25},
                )
            return QualityReport(
                output_path=str(out_mp4),
                overall_passed=True,
                score=100.0,
                checks=[QualityCheckItem(name="resolution", passed=True, detail="ok")],
            )

    runner = AutoRepairRunner(_FakeEditor(), _FakeQC(), max_attempts=2)  # type: ignore[arg-type]
    outcome = runner.run_with_repair(plan, profile, out_mp4)
    assert outcome.stopped_reason == "passed"
    assert outcome.quality_report.overall_passed is True
    assert len(outcome.applied_fixes) == 3
    assert len(recorded_overrides) == 2

    second_opts = recorded_overrides[1]
    assert second_opts.font_scale < 1.0
    assert second_opts.max_words_per_line == 3
    assert second_opts.bgm_gain_adjust_db == -3.0
    assert second_opts.enable_limiter is True
    assert abs(second_opts.subtitle_offset_sec - (-0.25)) < 1e-4
