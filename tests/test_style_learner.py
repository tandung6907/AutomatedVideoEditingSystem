"""Integration tests for Day 4 One-Time Style Learning, 5-File Profile, YAML & Persistent Memory."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from claude_integration.claude_client import ClaudeClient
from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin
from core.style_learner import (
    PROFILE_FILENAMES,
    StyleLearner,
    export_profile_yaml,
    import_profile_yaml,
    list_profile_backups,
    load_profile,
    rollback_profile,
    save_profile,
    validate_profile_integrity,
)
from core.video_analyzer import VideoAnalyzer
from memory.memory_store import MemoryStore


def _make_sample_video(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "testsrc=size=360x640:rate=24:duration=2.5",
            "-f", "lavfi", "-i", "sine=frequency=500:sample_rate=16000:duration=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def test_one_time_style_learning_content_separation_and_reload(tmp_path: Path) -> None:
    sample_video = tmp_path / "secret_sample_brand_xyz.mp4"
    _make_sample_video(sample_video)

    secret_phrase = "Xin chào tôi là Nguyễn Văn Bí Mật thương hiệu ABC999"

    def fake_asr(_wav: Path) -> dict:
        return {
            "backend": "mock",
            "language": "vi",
            "text": secret_phrase,
            "segments": [{"start_sec": 0.1, "end_sec": 2.3, "text": secret_phrase, "words": []}],
            "words": [],
        }

    analyzer = VideoAnalyzer()
    analysis = analyzer.analyze(sample_video, enable_asr=True, asr_transcriber=fake_asr)

    profiles_dir = tmp_path / "profiles"
    learner = StyleLearner(settings=Settings(ANTHROPIC_API_KEY=""))
    profile, saved_dir = learner.learn_and_save_profile(
        profiles_dir=profiles_dir,
        profile_name="brand_fast_style",
        analysis_data=analysis,
        display_name="Brand Fast Style",
        use_claude=False,
    )

    assert profile.learned_from_sample_rules_only is True
    for fname in PROFILE_FILENAMES:
        fpath = saved_dir / fname
        assert fpath.exists()
        raw_text = fpath.read_text(encoding="utf-8")
        # Content vs. Style separation: no sample transcript or sample video path leaked
        assert secret_phrase not in raw_text
        assert "ABC999" not in raw_text
        assert "secret_sample_brand_xyz.mp4" not in raw_text

    # Delete sample video completely, then reload profile in < 200ms
    sample_video.unlink()
    assert not sample_video.exists()

    t0 = time.perf_counter()
    reloaded = load_profile(profiles_dir, "brand_fast_style")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 200.0
    assert reloaded.profile_name == "brand_fast_style"
    assert reloaded.learned_from_sample_rules_only is True

    integrity = validate_profile_integrity(profiles_dir, "brand_fast_style")
    assert integrity["valid"] is True
    assert integrity["missing_files"] == []


def test_claude_style_learning_mock_and_yaml_backup_rollback(tmp_path: Path) -> None:
    sample_payload = {
        "profile_name": "claude_learned",
        "display_name": "Claude Learned Style",
        "version": "1.0.0",
        "description": "Phong cách năng động",
        "learned_from_sample_rules_only": True,
        "default_aspect_ratio": "9:16",
        "supported_aspect_ratios": ["9:16", "16:9", "1:1"],
        "pacing": {"cuts_per_minute_target": 26.0, "avg_shot_duration_sec": 2.3},
        "subtitle_rules": {"font_family": "Montserrat-Bold", "highlight_color": "#00FFAA"},
        "transition_rules": {"primary_cut_style": "hard_cut", "cut_on_beat": True},
        "color_grading": {"style_label": "vibrant_clean", "contrast": 1.15},
        "audio_rules": {"target_voice_lufs": -14.0, "bgm_mood_tags": ["upbeat"]},
    }

    class FakeMessages:
        def create(self, **_kwargs):
            return SimpleNamespace(
                content=[SimpleNamespace(text=f"```json\n{json.dumps(sample_payload)}\n```")],
                usage=SimpleNamespace(input_tokens=120, output_tokens=210),
            )

    fake_client = ClaudeClient(
        settings=Settings(ANTHROPIC_API_KEY="sk-ant-test-key"),
        client_factory=lambda **_kw: SimpleNamespace(messages=FakeMessages()),
    )
    learner = StyleLearner(claude_client=fake_client)
    analysis_stub = {
        "video_path": "C:\\Users\\Demo\\sample.mp4",
        "metadata": {"aspect_ratio": "9:16", "width": 1080, "height": 1920},
        "visual": {"color_tone_label": "vibrant"},
        "editing": {"cuts_per_minute": 25.0},
        "audio": {"transcript_text": "Lời thoại riêng tư mẫu", "loudness_lufs": -14.0},
        "subtitle": {"estimated_position": "lower_center_safe"},
    }
    learned = learner.learn_from_analysis("claude_learned", analysis_stub, use_claude=True)
    assert learned.pacing.cuts_per_minute_target == 26.0
    assert fake_client.last_usage["output_tokens"] == 210

    profiles_dir = tmp_path / "profiles"
    save_profile(profiles_dir, learned, overwrite=False)

    # YAML round-trip
    yaml_text = export_profile_yaml(learned)
    imported = import_profile_yaml(yaml_text)
    assert imported.subtitle_rules.highlight_color == "#00FFAA"

    # Overwrite creates backup & rollback restores v1.0.0
    modified = learned.model_copy(update={"version": "2.0.0", "description": "Updated v2"})
    save_profile(profiles_dir, modified, overwrite=True)
    backups = list_profile_backups(profiles_dir, "claude_learned")
    assert len(backups) == 1
    assert load_profile(profiles_dir, "claude_learned").version == "2.0.0"

    rollback_profile(profiles_dir, "claude_learned", backups[0])
    assert load_profile(profiles_dir, "claude_learned").version == "1.0.0"


def test_persistent_memory_preferences_runs_and_assets(tmp_path: Path) -> None:
    mem_dir = tmp_path / "memory"
    assets_dir = tmp_path / "assets"
    (assets_dir / "bgm").mkdir(parents=True)
    (assets_dir / "broll").mkdir(parents=True)
    (assets_dir / "bgm" / "upbeat_electronic.mp3").write_bytes(b"ID3test")
    (assets_dir / "broll" / "laptop_coding.mp4").write_bytes(b"mp4test")

    store1 = MemoryStore(memory_dir=mem_dir, assets_dir=assets_dir)
    pref = store1.add_preference(
        "Luôn giữ padding 100ms khi cắt khoảng lặng",
        category="pacing",
        profile_name="brand_fast_style",
    )
    store1.record_run(
        run_type="rough_cut",
        profile_name="brand_fast_style",
        input_name="clip.mp4",
        output_path="output/clip_out.mp4",
        aspect_ratio="9:16",
        status="completed",
    )

    # Reload in a fresh MemoryStore instance
    store2 = MemoryStore(memory_dir=mem_dir, assets_dir=assets_dir)
    prefs = store2.list_preferences(profile_name="brand_fast_style")
    assert len(prefs) == 1
    assert prefs[0]["id"] == pref["id"]

    runs = store2.list_runs()
    assert len(runs) == 1
    assert runs[0]["input_name"] == "clip.mp4"

    suggestions = store2.suggest_assets(mood_tags=["upbeat"], broll_keywords=["coding"])
    assert suggestions["bgm"][0]["name"] == "upbeat_electronic.mp3"
    assert suggestions["broll"][0]["name"] == "laptop_coding.mp4"

    assert store2.remove_preference(pref["id"]) is True
    assert store2.list_preferences() == []
