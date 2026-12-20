"""Unit and CLI tests for core.quick_editor and `.claude/skills/video-edit/scripts/edit_video.py`."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin
from core.quick_editor import QuickEditError, QuickVideoEditor

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SKILL_SCRIPT = _PROJECT_ROOT / ".claude" / "skills" / "video-edit" / "scripts" / "edit_video.py"


def _make_settings(tmp_path: Path) -> Settings:
    out_dir = tmp_path / "output"
    in_dir = tmp_path / "input"
    out_dir.mkdir(parents=True, exist_ok=True)
    in_dir.mkdir(parents=True, exist_ok=True)

    class QuickTestSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        anthropic_api_key: str = ""

        @property
        def output_dir(self) -> Path:
            return out_dir

        @property
        def input_dir(self) -> Path:
            return in_dir

    return QuickTestSettings()


def _run_ffmpeg(args: list[str]) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def _make_demo_av(path: Path, duration: float = 2.5, size: str = "320x240") -> None:
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={size}:rate=20:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ]
    )


def _make_demo_video_only(path: Path, duration: float = 1.5) -> None:
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=blue:size=320x240:rate=20:duration={duration}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ]
    )


def _make_video_with_silence(path: Path) -> None:
    # 0.8s tone + 1.4s silence + 0.8s tone = 3.0s total
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=20:duration=3.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=500:sample_rate=44100:duration=0.8",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono:d=1.4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=600:sample_rate=44100:duration=0.8",
            "-filter_complex",
            "[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ]
    )


def _make_png(path: Path) -> None:
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:d=0.1",
            "-frames:v",
            "1",
            str(path),
        ]
    )


def test_quick_editor_all_video_transforms(tmp_path: Path) -> None:
    editor = QuickVideoEditor(settings=_make_settings(tmp_path))

    av_clip = tmp_path / "clip_av.mp4"
    silent_clip = tmp_path / "clip_no_audio.mp4"
    silence_gap_clip = tmp_path / "clip_with_silence.mp4"
    logo = tmp_path / "logo.png"
    srt = tmp_path / "sub.srt"
    bgm = _PROJECT_ROOT / "assets" / "bgm" / "upbeat_starter_loop.wav"

    _make_demo_av(av_clip, duration=2.5)
    _make_demo_video_only(silent_clip, duration=1.5)
    _make_video_with_silence(silence_gap_clip)
    _make_png(logo)
    srt.write_text(
        "1\n00:00:00,200 --> 00:00:01,800\nXin chào các bạn đây là phụ đề tiếng Việt\n\n",
        encoding="utf-8",
    )

    # 1. info
    info = editor.info(av_clip)
    assert info["status"] == "ok"
    assert info["has_audio"] is True
    assert info["video"]["width"] == 320
    assert info["video"]["height"] == 240
    assert info["duration_sec"] == pytest.approx(2.5, abs=0.25)

    # 2. cut
    cut_out = tmp_path / "out_cut.mp4"
    cut_res = editor.cut(av_clip, cut_out, start=0.5, end=1.5)
    assert cut_out.is_file()
    assert cut_res["duration_sec"] == pytest.approx(1.0, abs=0.35)

    # 3. concat (mixed audio + video-only clip)
    concat_out = tmp_path / "out_concat.mp4"
    concat_res = editor.concat(concat_out, [av_clip, silent_clip])
    assert concat_out.is_file()
    assert concat_res["input_count"] == 2
    assert concat_res["duration_sec"] == pytest.approx(4.0, abs=0.4)

    # 4. speed (factor=2.5 tests chained atempo=2.0,atempo=1.25; also test no-audio clip)
    speed_out = tmp_path / "out_speed.mp4"
    speed_res = editor.speed(av_clip, speed_out, factor=2.5)
    assert speed_out.is_file()
    assert speed_res["duration_sec"] == pytest.approx(1.0, abs=0.35)

    speed_no_audio_out = tmp_path / "out_speed_silent.mp4"
    editor.speed(silent_clip, speed_no_audio_out, factor=1.5)
    assert speed_no_audio_out.is_file()

    # 5. resize (crop preset, pad preset, custom width/height)
    crop_out = tmp_path / "out_9x16.mp4"
    crop_res = editor.resize(av_clip, crop_out, preset="9:16", mode="crop")
    assert crop_res["width"] == 1080 and crop_res["height"] == 1920

    pad_out = tmp_path / "out_pad.mp4"
    pad_res = editor.resize(av_clip, pad_out, width=640, height=640, mode="pad")
    assert pad_res["width"] == 640 and pad_res["height"] == 640

    odd_out = tmp_path / "out_odd.mp4"
    odd_res = editor.resize(av_clip, odd_out, width=641, height=361, mode="pad")
    assert odd_res["width"] % 2 == 0 and odd_res["height"] % 2 == 0

    # 6. text (Vietnamese UTF-8 + timed interval)
    text_out = tmp_path / "out_text.mp4"
    editor.text(
        av_clip,
        text_out,
        text="Xin chào Việt Nam!",
        position="bottom",
        size=24,
        start=0.2,
        end=2.0,
    )
    assert text_out.is_file()

    # 7. watermark
    wm_out = tmp_path / "out_wm.mp4"
    editor.watermark(av_clip, wm_out, image_path=logo, position="top-right", scale=0.5, opacity=0.8)
    assert wm_out.is_file()

    # 8. music
    music_out = tmp_path / "out_music.mp4"
    editor.music(av_clip, music_out, audio_path=bgm, volume=0.2)
    assert music_out.is_file()

    # 9. remove-silence
    nosil_out = tmp_path / "out_nosilence.mp4"
    nosil_res = editor.remove_silence(silence_gap_clip, nosil_out, noise=-30.0, min_silence=0.6, pad=0.15)
    assert nosil_out.is_file()
    assert nosil_res["silences_detected"] >= 1
    assert nosil_res["removed_sec"] > 0.5
    assert nosil_res["duration_sec"] < 2.3

    # 10. subtitles
    sub_out = tmp_path / "out_sub.mp4"
    editor.subtitles(av_clip, sub_out, srt_path=srt, size=18)
    assert sub_out.is_file()

    # 11. compress
    comp_out = tmp_path / "out_comp.mp4"
    editor.compress(av_clip, comp_out, crf=28)
    assert comp_out.is_file()

    # 12. audio extraction
    audio_out = tmp_path / "out_audio.mp3"
    aud_res = editor.audio(av_clip, audio_out)
    assert audio_out.is_file()
    assert aud_res["operation"] == "audio"

    # 13. frames extraction
    frames_dir = tmp_path / "frames_dir"
    frames_res = editor.frames(av_clip, frames_dir, fps=1.0)
    assert frames_res["frame_count"] >= 2
    assert all(Path(p).is_file() for p in frames_res["frames"])


def test_quick_editor_transcribe_with_mock_whisper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    editor = QuickVideoEditor(settings=_make_settings(tmp_path))
    av_clip = tmp_path / "clip_av.mp4"
    _make_demo_av(av_clip, duration=1.5)

    class FakeWhisperModel:
        def __init__(self, model_name: str, compute_type: str = "int8") -> None:
            self.model_name = model_name
            self.compute_type = compute_type

        def transcribe(self, audio_path: str, language: str | None = None):
            segs = [
                SimpleNamespace(start=0.0, end=0.8, text=" Xin chào "),
                SimpleNamespace(start=0.9, end=1.4, text=" Thế giới "),
            ]
            return iter(segs), SimpleNamespace(language=language or "vi")

    import types

    fake_module = types.SimpleNamespace(WhisperModel=FakeWhisperModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)

    srt_out = tmp_path / "transcribed.srt"
    res = editor.transcribe(av_clip, srt_out, lang="vi", model="small")
    assert res["status"] == "ok"
    assert res["language"] == "vi"
    assert res["segment_count"] == 2
    content = srt_out.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:00,800\nXin chào" in content


def test_quick_editor_safety_guards(tmp_path: Path) -> None:
    editor = QuickVideoEditor(settings=_make_settings(tmp_path))
    av_clip = tmp_path / "clip_av.mp4"
    _make_demo_av(av_clip, duration=1.2)

    # Never overwrite input file in-place even with overwrite=True
    with pytest.raises(QuickEditError, match="ghi đè trực tiếp"):
        editor.cut(av_clip, av_clip, start=0.0, end=0.5, overwrite=True)

    # Refuse overwriting existing output unless overwrite=True
    existing_out = tmp_path / "existing.mp4"
    existing_out.write_bytes(b"placeholder")
    with pytest.raises(QuickEditError, match="--overwrite"):
        editor.cut(av_clip, existing_out, start=0.0, end=0.5, overwrite=False)

    # Missing input file raises QuickEditError
    with pytest.raises(QuickEditError, match="Không tìm thấy file"):
        editor.info(tmp_path / "does_not_exist.mp4")


def test_skill_cli_invocation(tmp_path: Path) -> None:
    av_clip = tmp_path / "cli_in.mp4"
    cut_out = tmp_path / "cli_out.mp4"
    _make_demo_av(av_clip, duration=2.0)

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}

    # info subcommand
    res_info = subprocess.run(
        [sys.executable, str(_SKILL_SCRIPT), "info", str(av_clip)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )
    assert res_info.returncode == 0, res_info.stderr
    assert "320x240" in res_info.stdout

    # cut subcommand
    res_cut = subprocess.run(
        [sys.executable, str(_SKILL_SCRIPT), "cut", str(av_clip), str(cut_out), "--start", "0.2", "--end", "1.2"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )
    assert res_cut.returncode == 0, res_cut.stderr
    assert cut_out.is_file()

    # non-overwrite error exits cleanly with code 1
    res_err = subprocess.run(
        [sys.executable, str(_SKILL_SCRIPT), "cut", str(av_clip), str(cut_out), "--start", "0", "--end", "0.5"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )
    assert res_err.returncode == 1
    assert "LỖI:" in res_err.stderr
