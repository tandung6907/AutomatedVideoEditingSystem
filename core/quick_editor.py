"""Core FFmpeg quick video editing engine shared by Claude `video-edit` skill and MCP Server.

Supports both standalone CLI execution (via `.claude/skills/video-edit/scripts/edit_video.py`)
and programmatic / MCP invocation without requiring system PATH `ffmpeg` or `ffprobe`
(automatically falls back to `imageio-ffmpeg` and `PyAV` from the project environment).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings
from core.export_manager import ExportManager
from core.media_tools import resolve_ffmpeg_bin, resolve_ffprobe_bin

VCODEC = ["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p"]
ACODEC = ["-c:a", "aac", "-b:a", "160k"]

PRESETS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "720p": (1280, 720),
    "1080p": (1920, 1080),
}

POS_TEXT: dict[str, str] = {
    "top": "x=(w-text_w)/2:y=h*0.08",
    "center": "x=(w-text_w)/2:y=(h-text_h)/2",
    "bottom": "x=(w-text_w)/2:y=h*0.85-text_h",
}

POS_IMG: dict[str, str] = {
    "top-left": "20:20",
    "top-right": "W-w-20:20",
    "bottom-left": "20:H-h-20",
    "bottom-right": "W-w-20:H-h-20",
}


def even_dim(value: int, minimum: int = 2) -> int:
    """FFmpeg yuv420p requires even width/height; snap down to a safe even size."""
    val = max(minimum, int(value))
    return val if val % 2 == 0 else val - 1

SUPPORTED_OPERATIONS: tuple[str, ...] = (
    "cut",
    "concat",
    "speed",
    "resize",
    "text",
    "watermark",
    "music",
    "remove-silence",
    "subtitles",
    "compress",
    "audio",
    "transcribe",
)


class QuickEditError(RuntimeError):
    """Raised when a quick video editing operation fails validation or execution."""


def esc_filter_path(p: str | Path) -> str:
    """Escape a filesystem path for safe use inside FFmpeg filter graphs (Windows-safe)."""
    resolved = str(Path(p).resolve()).replace("\\", "/")
    return (
        resolved.replace(":", r"\:")
        .replace("'", r"\'")
        .replace("[", r"\[")
        .replace("]", r"\]")
        .replace(",", r"\,")
        .replace(";", r"\;")
    )


def find_default_unicode_font(assets_dir: Path | None = None) -> str | None:
    """Locate a Unicode-capable .ttf/.otf font for Vietnamese drawtext rendering."""
    candidates: list[Path] = []
    if assets_dir is not None:
        fonts_dir = Path(assets_dir) / "fonts"
        if fonts_dir.is_dir():
            for ext in ("*.ttf", "*.otf"):
                candidates.extend(sorted(fonts_dir.glob(ext)))

    candidates.extend(
        [
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/tahoma.ttf"),
            Path("/Library/Fonts/Arial.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ]
    )
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def check_input(path: str | Path) -> Path:
    """Verify input file exists and return its Path."""
    p = Path(path)
    if not p.is_file():
        raise QuickEditError(f"Không tìm thấy file: {path}")
    return p


def check_output(
    path: str | Path,
    overwrite: bool,
    input_paths: tuple[str | Path, ...] | list[str | Path] = (),
) -> Path:
    """Validate output path safety: never overwrite inputs, respect overwrite flag, create parents."""
    p = Path(path)
    resolved_out = p.resolve()
    for inp in input_paths:
        if inp and Path(inp).resolve() == resolved_out:
            raise QuickEditError(
                f"Không được ghi đè trực tiếp lên file đầu vào: {path}. Hãy chọn tên file mới."
            )
    if p.exists() and not overwrite:
        raise QuickEditError(f"File đầu ra đã tồn tại: {path}. Dùng --overwrite nếu muốn ghi đè.")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def atempo_chain(factor: float) -> str:
    """Build chained atempo filters (FFmpeg atempo accepts 0.5-2.0 per stage)."""
    if factor <= 0:
        raise QuickEditError("--factor phải > 0")
    chain: list[str] = []
    remaining = float(factor)
    while remaining > 2.0:
        chain.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        chain.append("atempo=0.5")
        remaining /= 0.5
    chain.append(f"atempo={remaining:.4f}")
    return ",".join(chain)


def fmt_ts(t: float) -> str:
    """Format seconds into SRT timestamp HH:MM:SS,mmm."""
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


class QuickVideoEditor:
    """FFmpeg-backed quick video editor implementing the 14 `video-edit` skill commands."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._export_manager = ExportManager(settings=self.settings)

    def _ffmpeg_bin(self) -> str:
        try:
            return resolve_ffmpeg_bin(self.settings)
        except RuntimeError as exc:
            raise QuickEditError(str(exc)) from exc

    def _ffprobe_bin(self) -> str | None:
        return resolve_ffprobe_bin(self.settings)

    def _ff(self, *args: str) -> list[str]:
        return [self._ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", *args]

    def _run(
        self,
        cmd: list[str],
        capture: bool = False,
        timeout: int = 600,
    ) -> subprocess.CompletedProcess[str] | None:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise QuickEditError(
                f"Lệnh FFmpeg vượt quá thời gian cho phép ({timeout}s)."
            ) from exc
        if result.returncode != 0:
            err_tail = (result.stderr or "").strip()[-3000:]
            if err_tail:
                print(err_tail, file=sys.stderr)
            raise QuickEditError(
                f"Lệnh thất bại (mã {result.returncode}): {' '.join(cmd[:4])} ... {err_tail}".strip()
            )
        return result if capture else None

    def probe(self, path: str | Path) -> dict[str, Any]:
        """Inspect media container & streams via ffprobe or PyAV fallback."""
        target = check_input(path)
        ffprobe_bin = self._ffprobe_bin()
        if ffprobe_bin:
            res = self._run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-print_format",
                    "json",
                    "-show_format",
                    "-show_streams",
                    str(target),
                ],
                capture=True,
            )
            assert res is not None
            return json.loads(res.stdout)

        # Fallback to PyAV when ffprobe binary is absent (e.g., imageio-ffmpeg environment)
        try:
            import av  # lazy import so lightweight cloud boot stays fast
        except ImportError as exc:
            raise QuickEditError(
                "Không tìm thấy 'ffprobe' và thiếu thư viện 'av' (PyAV) để đọc thông số video."
            ) from exc

        streams: list[dict[str, Any]] = []
        with av.open(str(target)) as container:
            dur = 0.0
            if container.duration is not None:
                dur = float(container.duration) / 1_000_000.0
            else:
                for s in container.streams:
                    if s.duration is not None and s.time_base is not None:
                        dur = max(dur, float(s.duration * s.time_base))

            for s in container.streams:
                if s.type == "video":
                    rate = s.average_rate or s.guessed_rate
                    rate_str = f"{rate.numerator}/{rate.denominator}" if rate else "0/1"
                    streams.append(
                        {
                            "codec_type": "video",
                            "codec_name": s.codec_context.name,
                            "width": int(s.codec_context.width),
                            "height": int(s.codec_context.height),
                            "r_frame_rate": rate_str,
                        }
                    )
                elif s.type == "audio":
                    streams.append(
                        {
                            "codec_type": "audio",
                            "codec_name": s.codec_context.name,
                            "sample_rate": str(s.codec_context.sample_rate or 0),
                            "channels": int(s.codec_context.channels or 0),
                        }
                    )

        return {
            "format": {
                "duration": f"{dur:.6f}",
                "size": str(target.stat().st_size),
            },
            "streams": streams,
        }

    def has_audio(self, path: str | Path) -> bool:
        return any(s.get("codec_type") == "audio" for s in self.probe(path).get("streams", []))

    def video_size(self, path: str | Path) -> tuple[int, int]:
        for s in self.probe(path).get("streams", []):
            if s.get("codec_type") == "video":
                return int(s["width"]), int(s["height"])
        raise QuickEditError("File không có luồng video.")

    def duration(self, path: str | Path) -> float:
        return float(self.probe(path)["format"]["duration"])

    def _summarize_output(self, output_path: Path, operation: str, **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": "ok",
            "operation": operation,
            "output_path": str(output_path),
            "size_mb": round(output_path.stat().st_size / 1_000_000, 3),
        }
        try:
            d = self.probe(output_path)
            payload["duration_sec"] = round(float(d["format"].get("duration") or 0.0), 3)
            for s in d.get("streams", []):
                if s.get("codec_type") == "video":
                    payload["width"] = int(s["width"])
                    payload["height"] = int(s["height"])
                    break
        except Exception:
            pass
        payload.update(extra)
        return payload

    def _default_output_path(self, input_path: str | Path, operation: str, suffix: str = "") -> Path:
        src = Path(input_path) if input_path else Path("output.mp4")
        ext_map = {"audio": ".mp3", "transcribe": ".srt"}
        ext = ext_map.get(operation, src.suffix or ".mp4")
        tag = suffix or operation.replace("-", "_")
        fname = f"{src.stem}__{tag}{ext}"
        return self._export_manager.resolve_unique_filepath(self.settings.output_dir, fname)

    # ------------------------------------------------------------------ 14 operations
    def info(self, input_path: str | Path) -> dict[str, Any]:
        check_input(input_path)
        d = self.probe(input_path)
        fmt = d["format"]
        dur_sec = float(fmt["duration"])
        size_mb = int(fmt["size"]) / 1_000_000

        lines = [
            f"File     : {input_path}",
            f"Độ dài   : {dur_sec:.2f} giây",
            f"Dung lượng: {size_mb:.2f} MB",
        ]
        video_info: dict[str, Any] | None = None
        audio_info: dict[str, Any] | None = None
        for s in d.get("streams", []):
            if s.get("codec_type") == "video" and video_info is None:
                video_info = {
                    "codec": s.get("codec_name"),
                    "width": int(s["width"]),
                    "height": int(s["height"]),
                    "fps": s.get("r_frame_rate"),
                }
                lines.append(
                    f"Video    : {s['codec_name']} {s['width']}x{s['height']} "
                    f"@ {s.get('r_frame_rate')} fps"
                )
            elif s.get("codec_type") == "audio" and audio_info is None:
                audio_info = {
                    "codec": s.get("codec_name"),
                    "sample_rate": s.get("sample_rate"),
                    "channels": s.get("channels"),
                }
                lines.append(
                    f"Audio    : {s['codec_name']} {s.get('sample_rate')} Hz, "
                    f"{s.get('channels')} kênh"
                )

        return {
            "status": "ok",
            "file": str(input_path),
            "duration_sec": round(dur_sec, 3),
            "size_mb": round(size_mb, 3),
            "has_audio": audio_info is not None,
            "video": video_info,
            "audio": audio_info,
            "formatted_text": "\n".join(lines),
        }

    def cut(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        start: float = 0.0,
        end: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if start < 0:
            raise QuickEditError("--start phải >= 0")
        if end is not None and end <= start:
            raise QuickEditError("--end phải lớn hơn --start")
        try:
            total_dur = self.duration(inp)
            if total_dur > 0 and start >= total_dur:
                raise QuickEditError(
                    f"--start ({start}s) vượt quá độ dài video ({total_dur:.2f}s)."
                )
            if end is not None and total_dur > 0:
                end = min(end, total_dur)
        except QuickEditError:
            raise
        except Exception:
            pass
        # Decode then seek so cut points are frame-accurate (input-seek can land on keyframes only).
        args = ["-i", str(inp), "-ss", str(start)]
        if end is not None:
            args += ["-t", str(end - start)]
        audio_args = ACODEC if self.has_audio(inp) else ["-an"]
        self._run(self._ff(*args, *VCODEC, *audio_args, str(out)))
        return self._summarize_output(out, "cut", start=start, end=end)

    def concat(
        self,
        output_path: str | Path,
        input_paths: list[str | Path],
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        if not input_paths:
            raise QuickEditError("Cần ít nhất 1 video đầu vào để ghép.")
        checked_inputs = [check_input(f) for f in input_paths]
        out = check_output(output_path, overwrite, input_paths=checked_inputs)

        raw_w, raw_h = self.video_size(checked_inputs[0])
        w, h = even_dim(raw_w), even_dim(raw_h)
        n = len(checked_inputs)
        inputs_args: list[str] = []
        parts: list[str] = []
        for i, f in enumerate(checked_inputs):
            inputs_args += ["-i", str(f)]
            parts.append(
                f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{i}]"
            )
            if self.has_audio(f):
                parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
            else:
                dur = max(0.05, self.duration(f))
                parts.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={dur:.3f}[a{i}]")
        streams = "".join(f"[v{i}][a{i}]" for i in range(n))
        parts.append(f"{streams}concat=n={n}:v=1:a=1[v][a]")
        self._run(
            self._ff(
                *inputs_args,
                "-filter_complex",
                ";".join(parts),
                "-map",
                "[v]",
                "-map",
                "[a]",
                *VCODEC,
                *ACODEC,
                str(out),
            )
        )
        return self._summarize_output(out, "concat", input_count=n)

    def speed(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        factor: float,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if factor <= 0:
            raise QuickEditError("--factor phải > 0")
        vf = f"setpts=PTS/{factor}"
        if self.has_audio(inp):
            self._run(
                self._ff(
                    "-i",
                    str(inp),
                    "-filter:v",
                    vf,
                    "-filter:a",
                    atempo_chain(factor),
                    *VCODEC,
                    *ACODEC,
                    str(out),
                )
            )
        else:
            self._run(self._ff("-i", str(inp), "-filter:v", vf, *VCODEC, "-an", str(out)))
        return self._summarize_output(out, "speed", factor=factor)

    def resize(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        preset: str | None = None,
        width: int | None = None,
        height: int | None = None,
        mode: str = "crop",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if preset:
            if preset not in PRESETS:
                raise QuickEditError(f"Preset không hợp lệ: {preset}. Chọn trong: {', '.join(PRESETS)}")
            w, h = PRESETS[preset]
        elif width and height:
            w, h = even_dim(int(width)), even_dim(int(height))
        else:
            raise QuickEditError("Cần --preset hoặc cả --width và --height.")
        if mode not in ("crop", "pad"):
            raise QuickEditError("--mode chỉ nhận 'crop' hoặc 'pad'.")

        if mode == "crop":
            vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
        else:
            vf = (
                f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
            )
        audio_args = ["-c:a", "copy"] if self.has_audio(inp) else ["-an"]
        self._run(self._ff("-i", str(inp), "-vf", vf, *VCODEC, *audio_args, str(out)))
        return self._summarize_output(out, "resize", width=w, height=h, mode=mode)

    def text(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        text: str,
        position: str = "bottom",
        size: int = 48,
        color: str = "white",
        font: str | None = None,
        start: float | None = None,
        end: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if position not in POS_TEXT:
            raise QuickEditError(f"--position không hợp lệ: {position}. Chọn trong: {', '.join(POS_TEXT)}")

        if start is not None and start < 0:
            raise QuickEditError("--start phải >= 0")
        if end is not None and end <= 0:
            raise QuickEditError("--end phải > 0")
        if start is not None and end is not None and end <= start:
            raise QuickEditError("--end phải lớn hơn --start")

        resolved_font = font or find_default_unicode_font(self.settings.assets_dir)
        if font:
            check_input(font)

        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            tf.write(text)
            text_file = tf.name

        try:
            dt = (
                f"drawtext=textfile='{esc_filter_path(text_file)}':fontsize={size}:"
                f"fontcolor={color}:box=1:boxcolor=black@0.5:boxborderw=12:{POS_TEXT[position]}"
            )
            if resolved_font:
                dt += f":fontfile='{esc_filter_path(resolved_font)}'"
            if start is not None and end is not None:
                dt += f":enable='between(t,{start},{end})'"
            elif start is not None:
                dt += f":enable='gte(t,{start})'"
            elif end is not None:
                dt += f":enable='lte(t,{end})'"
            audio_args = ["-c:a", "copy"] if self.has_audio(inp) else ["-an"]
            self._run(self._ff("-i", str(inp), "-vf", dt, *VCODEC, *audio_args, str(out)))
        finally:
            Path(text_file).unlink(missing_ok=True)
        return self._summarize_output(out, "text", position=position)

    def watermark(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        image_path: str | Path,
        position: str = "top-right",
        scale: float = 0.15,
        opacity: float = 0.8,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        img = check_input(image_path)
        out = check_output(output_path, overwrite, input_paths=(inp, img))
        if position not in POS_IMG:
            raise QuickEditError(f"--position không hợp lệ: {position}. Chọn trong: {', '.join(POS_IMG)}")
        safe_scale = max(0.02, min(1.0, float(scale)))
        safe_opacity = max(0.05, min(1.0, float(opacity)))
        fc = (
            f"[1:v]scale='max(2,trunc(iw*{safe_scale}/2)*2)':'max(2,trunc(ih*{safe_scale}/2)*2)',format=rgba,"
            f"colorchannelmixer=aa={safe_opacity}[wm];"
            f"[0:v][wm]overlay={POS_IMG[position]}"
        )
        audio_args = ["-c:a", "copy"] if self.has_audio(inp) else ["-an"]
        self._run(self._ff("-i", str(inp), "-i", str(img), "-filter_complex", fc, *VCODEC, *audio_args, str(out)))
        return self._summarize_output(out, "watermark", position=position)

    def music(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        audio_path: str | Path,
        volume: float = 0.2,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        aud = check_input(audio_path)
        out = check_output(output_path, overwrite, input_paths=(inp, aud))
        safe_vol = max(0.0, float(volume))
        a_fmt = "aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
        if self.has_audio(inp):
            fc = (
                f"[0:a]{a_fmt}[orig];"
                f"[1:a]volume={safe_vol},{a_fmt}[m];"
                f"[orig][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
            )
        else:
            dur = max(0.1, self.duration(inp))
            fc = f"[1:a]atrim=start=0:end={dur:.3f},asetpts=PTS-STARTPTS,volume={safe_vol},{a_fmt}[a]"
        music_cmd = (
            "-i",
            str(inp),
            "-stream_loop",
            "-1",
            "-i",
            str(aud),
            "-filter_complex",
            fc,
            "-map",
            "0:v",
            "-map",
            "[a]",
        )
        try:
            self._run(self._ff(*music_cmd, "-c:v", "copy", *ACODEC, "-shortest", str(out)))
        except QuickEditError:
            if out.exists():
                out.unlink(missing_ok=True)
            self._run(self._ff(*music_cmd, *VCODEC, *ACODEC, "-shortest", str(out)))
        return self._summarize_output(out, "music", volume=volume)

    def detect_silence(
        self,
        path: str | Path,
        noise_db: float,
        min_dur: float,
    ) -> tuple[list[tuple[float, float]], float]:
        target = check_input(path)
        res = subprocess.run(
            [
                self._ffmpeg_bin(),
                "-hide_banner",
                "-nostats",
                "-i",
                str(target),
                "-af",
                f"silencedetect=noise={noise_db}dB:d={min_dur}",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            raise QuickEditError(
                f"Không thể phân tích khoảng im lặng: {(res.stderr or '').strip()[-1000:]}"
            )
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", res.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", res.stderr)]
        total = self.duration(target)
        if len(starts) > len(ends):
            ends.append(total)
        return list(zip(starts, ends)), total

    def remove_silence(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        noise: float = -30.0,
        min_silence: float = 0.6,
        pad: float = 0.15,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if not self.has_audio(inp):
            raise QuickEditError("Video không có audio nên không thể phát hiện đoạn im lặng.")

        silences, total = self.detect_silence(inp, noise, min_silence)
        keep: list[tuple[float, float]] = []
        cursor = 0.0
        for s, e in silences:
            seg_end = min(total, s + pad)
            if seg_end - cursor > 0.05:
                keep.append((cursor, seg_end))
            cursor = max(cursor, max(0.0, e - pad))
        if total - cursor > 0.05:
            keep.append((cursor, total))

        if not keep:
            raise QuickEditError("Không còn đoạn nào có tiếng. Thử tăng --noise (ví dụ -25).")

        removed = max(0.0, total - sum(e - s for s, e in keep))
        parts: list[str] = []
        for i, (s, e) in enumerate(keep):
            seg_dur = max(0.05, e - s)
            fade_d = min(0.008, seg_dur * 0.2)
            fade_out_st = max(0.0, seg_dur - fade_d)
            parts.append(f"[0:v]trim={s:.3f}:{e:.3f},setpts=PTS-STARTPTS[v{i}]")
            parts.append(
                f"[0:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade_d:.4f},afade=t=out:st={fade_out_st:.4f}:d={fade_d:.4f}[a{i}]"
            )
        n = len(keep)
        parts.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]")

        filter_graph = ";\n".join(parts)
        if len(filter_graph) < 16000:
            self._run(
                self._ff(
                    "-i",
                    str(inp),
                    "-filter_complex",
                    filter_graph,
                    "-map",
                    "[v]",
                    "-map",
                    "[a]",
                    *VCODEC,
                    *ACODEC,
                    str(out),
                )
            )
        else:
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
                tf.write(filter_graph)
                script = tf.name
            try:
                try:
                    self._run(
                        self._ff(
                            "-i",
                            str(inp),
                            "-/filter_complex",
                            script,
                            "-map",
                            "[v]",
                            "-map",
                            "[a]",
                            *VCODEC,
                            *ACODEC,
                            str(out),
                        )
                    )
                except QuickEditError as exc:
                    if "Unrecognized option" not in str(exc):
                        raise
                    self._run(
                        self._ff(
                            "-i",
                            str(inp),
                            "-filter_complex_script",
                            script,
                            "-map",
                            "[v]",
                            "-map",
                            "[a]",
                            *VCODEC,
                            *ACODEC,
                            str(out),
                        )
                    )
            finally:
                Path(script).unlink(missing_ok=True)

        return self._summarize_output(
            out,
            "remove-silence",
            silences_detected=len(silences),
            kept_segments=n,
            removed_sec=round(removed, 2),
            original_duration_sec=round(total, 2),
        )

    def subtitles(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        srt_path: str | Path,
        size: int = 22,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        srt = check_input(srt_path)
        out = check_output(output_path, overwrite, input_paths=(inp, srt))
        style = f"FontSize={size},Outline=2,MarginV=40"
        fonts_dir = self.settings.assets_dir / "fonts"
        if fonts_dir.is_dir():
            vf = f"subtitles='{esc_filter_path(srt)}':fontsdir='{esc_filter_path(fonts_dir)}':force_style='{style}'"
        else:
            vf = f"subtitles='{esc_filter_path(srt)}':force_style='{style}'"
        audio_args = ["-c:a", "copy"] if self.has_audio(inp) else ["-an"]
        self._run(self._ff("-i", str(inp), "-vf", vf, *VCODEC, *audio_args, str(out)))
        return self._summarize_output(out, "subtitles", srt_path=str(srt))

    def compress(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        crf: int = 28,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if not (0 <= int(crf) <= 51):
            raise QuickEditError("--crf phải nằm trong khoảng 0 đến 51.")
        audio_args = ["-c:a", "aac", "-b:a", "128k"] if self.has_audio(inp) else ["-an"]
        self._run(
            self._ff(
                "-i",
                str(inp),
                "-c:v",
                "libx264",
                "-crf",
                str(crf),
                "-preset",
                "slow",
                "-pix_fmt",
                "yuv420p",
                *audio_args,
                "-movflags",
                "+faststart",
                str(out),
            )
        )
        return self._summarize_output(out, "compress", crf=crf)

    def audio(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        if not self.has_audio(inp):
            raise QuickEditError("Video đầu vào không có luồng audio để tách.")
        self._run(self._ff("-i", str(inp), "-vn", str(out)))
        return self._summarize_output(out, "audio")

    def frames(
        self,
        input_path: str | Path,
        outdir: str | Path,
        *,
        fps: float = 1.0,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        if fps <= 0:
            raise QuickEditError("--fps phải > 0")
        out = Path(outdir)
        out.mkdir(parents=True, exist_ok=True)
        self._run(
            self._ff(
                "-i",
                str(inp),
                "-vf",
                f"fps={fps},scale=640:-2",
                "-q:v",
                "3",
                str(out / "frame_%04d.jpg"),
            )
        )
        frame_files = sorted(out.glob("frame_*.jpg"))
        return {
            "status": "ok",
            "operation": "frames",
            "outdir": str(out),
            "frame_count": len(frame_files),
            "frames": [str(p) for p in frame_files],
        }

    def transcribe(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        lang: str | None = None,
        model: str = "small",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        inp = check_input(input_path)
        out = check_output(output_path, overwrite, input_paths=(inp,))
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise QuickEditError("Cần cài: pip install faster-whisper") from exc

        whisper = WhisperModel(model, compute_type="int8")
        segments, info = whisper.transcribe(str(inp), language=lang)
        count = 0
        with open(out, "w", encoding="utf-8") as f:
            for i, seg in enumerate(segments, 1):
                count = i
                f.write(f"{i}\n{fmt_ts(seg.start)} --> {fmt_ts(seg.end)}\n{seg.text.strip()}\n\n")
        return {
            "status": "ok",
            "operation": "transcribe",
            "output_path": str(out),
            "language": getattr(info, "language", lang or "unknown"),
            "segment_count": count,
        }

    def execute(
        self,
        operation: str,
        *,
        input_path: str = "",
        output_path: str = "",
        inputs: list[str] | None = None,
        params: dict[str, Any] | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Unified dispatcher for MCP tools to invoke any quick-edit transform cleanly."""
        op = (operation or "").strip().lower()
        p = dict(params or {})

        if op not in SUPPORTED_OPERATIONS:
            raise QuickEditError(
                f"Thao tác '{operation}' không được hỗ trợ. Chọn trong: {', '.join(SUPPORTED_OPERATIONS)}"
            )

        if op == "concat":
            clip_list = list(inputs or p.get("inputs") or [])
            if not clip_list:
                raise QuickEditError("Thao tác 'concat' cần danh sách 'inputs' gồm các đường dẫn video.")
            resolved_out = Path(output_path) if output_path.strip() else self._default_output_path(clip_list[0], "concat")
            return self.concat(resolved_out, clip_list, overwrite=overwrite)

        if not input_path.strip():
            raise QuickEditError(f"Thao tác '{op}' cần 'input_path'.")

        resolved_out = Path(output_path) if output_path.strip() else self._default_output_path(input_path, op)

        if op == "cut":
            end_raw = p.get("end")
            end_val = None if end_raw in (None, "") else float(end_raw)
            return self.cut(
                input_path,
                resolved_out,
                start=float(p.get("start", 0.0) or 0.0),
                end=end_val,
                overwrite=overwrite,
            )
        if op == "speed":
            if "factor" not in p:
                raise QuickEditError("Thao tác 'speed' cần params={'factor': <số > 0>}.")
            return self.speed(input_path, resolved_out, factor=float(p["factor"]), overwrite=overwrite)
        if op == "resize":
            return self.resize(
                input_path,
                resolved_out,
                preset=p.get("preset"),
                width=int(p["width"]) if p.get("width") is not None else None,
                height=int(p["height"]) if p.get("height") is not None else None,
                mode=str(p.get("mode", "crop")),
                overwrite=overwrite,
            )
        if op == "text":
            if not p.get("text"):
                raise QuickEditError("Thao tác 'text' cần params={'text': '...'}.")
            return self.text(
                input_path,
                resolved_out,
                text=str(p["text"]),
                position=str(p.get("position", "bottom")),
                size=int(p.get("size", 48)),
                color=str(p.get("color", "white")),
                font=p.get("font"),
                start=float(p["start"]) if p.get("start") is not None else None,
                end=float(p["end"]) if p.get("end") is not None else None,
                overwrite=overwrite,
            )
        if op == "watermark":
            img_path = p.get("image") or p.get("image_path")
            if not img_path:
                raise QuickEditError("Thao tác 'watermark' cần params={'image': '<đường dẫn ảnh>'}.")
            return self.watermark(
                input_path,
                resolved_out,
                image_path=str(img_path),
                position=str(p.get("position", "top-right")),
                scale=float(p.get("scale", 0.15)),
                opacity=float(p.get("opacity", 0.8)),
                overwrite=overwrite,
            )
        if op == "music":
            aud_path = p.get("audio") or p.get("audio_path")
            if not aud_path:
                raise QuickEditError("Thao tác 'music' cần params={'audio': '<đường dẫn nhạc>'}.")
            return self.music(
                input_path,
                resolved_out,
                audio_path=str(aud_path),
                volume=float(p.get("volume", 0.2)),
                overwrite=overwrite,
            )
        if op == "remove-silence":
            return self.remove_silence(
                input_path,
                resolved_out,
                noise=float(p.get("noise", -30.0)),
                min_silence=float(p.get("min_silence", 0.6)),
                pad=float(p.get("pad", 0.15)),
                overwrite=overwrite,
            )
        if op == "subtitles":
            srt_path = p.get("srt") or p.get("srt_path")
            if not srt_path:
                raise QuickEditError("Thao tác 'subtitles' cần params={'srt': '<đường dẫn .srt>'}.")
            return self.subtitles(
                input_path,
                resolved_out,
                srt_path=str(srt_path),
                size=int(p.get("size", 22)),
                overwrite=overwrite,
            )
        if op == "compress":
            return self.compress(
                input_path,
                resolved_out,
                crf=int(p.get("crf", 28)),
                overwrite=overwrite,
            )
        if op == "audio":
            return self.audio(input_path, resolved_out, overwrite=overwrite)
        if op == "transcribe":
            return self.transcribe(
                input_path,
                resolved_out,
                lang=p.get("lang"),
                model=str(p.get("model", "small")),
                overwrite=overwrite,
            )
        raise QuickEditError(f"Thao tác chưa được xử lý: {op}")


# ----------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    """Build the 14-subcommand CLI matching the `video-edit` skill contract."""
    p = argparse.ArgumentParser(description="Chỉnh sửa video bằng FFmpeg")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name: str, fn: Any, help_: str, inp: bool = True, out: bool = True) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        if inp:
            sp.add_argument("input")
        if out:
            sp.add_argument("output")
        sp.add_argument("--overwrite", action="store_true", help="Cho phép ghi đè file đầu ra")
        sp.set_defaults(func=fn)
        return sp

    def _cli_info(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        print(ed.info(a.input)["formatted_text"])

    def _cli_cut(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.cut(a.input, a.output, start=a.start, end=a.end, overwrite=a.overwrite)

    def _cli_concat(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.concat(a.output, a.inputs, overwrite=a.overwrite)

    def _cli_speed(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.speed(a.input, a.output, factor=a.factor, overwrite=a.overwrite)

    def _cli_resize(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.resize(
            a.input,
            a.output,
            preset=a.preset,
            width=a.width,
            height=a.height,
            mode=a.mode,
            overwrite=a.overwrite,
        )

    def _cli_text(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.text(
            a.input,
            a.output,
            text=a.text,
            position=a.position,
            size=a.size,
            color=a.color,
            font=a.font,
            start=a.start,
            end=a.end,
            overwrite=a.overwrite,
        )

    def _cli_watermark(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.watermark(
            a.input,
            a.output,
            image_path=a.image,
            position=a.position,
            scale=a.scale,
            opacity=a.opacity,
            overwrite=a.overwrite,
        )

    def _cli_music(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.music(a.input, a.output, audio_path=a.audio, volume=a.volume, overwrite=a.overwrite)

    def _cli_remove_silence(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        res = ed.remove_silence(
            a.input,
            a.output,
            noise=a.noise,
            min_silence=a.min_silence,
            pad=a.pad,
            overwrite=a.overwrite,
        )
        print(
            f"Phát hiện {res['silences_detected']} đoạn im lặng; "
            f"bỏ {res['removed_sec']:.1f}s trên tổng {res['original_duration_sec']:.1f}s."
        )

    def _cli_subtitles(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.subtitles(a.input, a.output, srt_path=a.srt, size=a.size, overwrite=a.overwrite)

    def _cli_compress(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.compress(a.input, a.output, crf=a.crf, overwrite=a.overwrite)

    def _cli_audio(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        ed.audio(a.input, a.output, overwrite=a.overwrite)

    def _cli_frames(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        res = ed.frames(a.input, a.outdir, fps=a.fps)
        print(f"Đã lưu {res['frame_count']} khung hình vào {res['outdir']}")

    def _cli_transcribe(ed: QuickVideoEditor, a: argparse.Namespace) -> None:
        res = ed.transcribe(a.input, a.output, lang=a.lang, model=a.model, overwrite=a.overwrite)
        print(f"Đã tạo phụ đề: {res['output_path']} (ngôn ngữ: {res['language']})")

    add("info", _cli_info, "Xem thông tin video", out=False).set_defaults(overwrite=False)

    s = add("cut", _cli_cut, "Cắt đoạn từ --start đến --end (giây)")
    s.add_argument("--start", type=float, default=0.0)
    s.add_argument("--end", type=float)

    s = sub.add_parser("concat", help="Ghép nhiều clip theo thứ tự")
    s.add_argument("output")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--overwrite", action="store_true")
    s.set_defaults(func=_cli_concat)

    s = add("speed", _cli_speed, "Đổi tốc độ (1.25 = nhanh hơn, 0.5 = chậm đi)")
    s.add_argument("--factor", type=float, required=True)

    s = add("resize", _cli_resize, "Đổi khung hình / độ phân giải")
    s.add_argument("--preset", choices=list(PRESETS))
    s.add_argument("--width", type=int)
    s.add_argument("--height", type=int)
    s.add_argument(
        "--mode",
        choices=["crop", "pad"],
        default="crop",
        help="crop: cắt phần thừa; pad: thêm viền đen",
    )

    s = add("text", _cli_text, "Chèn chữ lên video")
    s.add_argument("--text", required=True)
    s.add_argument("--position", choices=list(POS_TEXT), default="bottom")
    s.add_argument("--size", type=int, default=48)
    s.add_argument("--color", default="white")
    s.add_argument("--font", help="Đường dẫn file font .ttf (cần cho tiếng Việt trên một số máy)")
    s.add_argument("--start", type=float)
    s.add_argument("--end", type=float)

    s = add("watermark", _cli_watermark, "Chèn logo/watermark")
    s.add_argument("--image", required=True)
    s.add_argument("--position", choices=list(POS_IMG), default="top-right")
    s.add_argument("--scale", type=float, default=0.15, help="Tỉ lệ so với chiều rộng logo gốc")
    s.add_argument("--opacity", type=float, default=0.8)

    s = add("music", _cli_music, "Thêm nhạc nền (tự lặp cho đủ độ dài)")
    s.add_argument("--audio", required=True)
    s.add_argument("--volume", type=float, default=0.2)

    s = add("remove-silence", _cli_remove_silence, "Cắt bỏ các đoạn im lặng")
    s.add_argument("--noise", type=float, default=-30, help="Ngưỡng dB coi là im lặng")
    s.add_argument("--min-silence", type=float, default=0.6, help="Im lặng tối thiểu (giây)")
    s.add_argument("--pad", type=float, default=0.15, help="Chừa đệm quanh đoạn có tiếng (giây)")

    s = add("subtitles", _cli_subtitles, "Gắn cứng phụ đề .srt vào hình")
    s.add_argument("--srt", required=True)
    s.add_argument("--size", type=int, default=22)

    s = add("compress", _cli_compress, "Nén giảm dung lượng")
    s.add_argument("--crf", type=int, default=28, help="18 đẹp/nặng ... 32 nhẹ/giảm chất lượng")

    add("audio", _cli_audio, "Tách audio (đuôi file đầu ra quyết định định dạng)")

    s = add("frames", _cli_frames, "Trích khung hình ra ảnh để xem", out=False)
    s.set_defaults(overwrite=False)
    s.add_argument("outdir")
    s.add_argument("--fps", type=float, default=1.0)

    s = add("transcribe", _cli_transcribe, "Chép lời thành file .srt (cần faster-whisper)")
    s.add_argument("--lang", default=None, help="Mã ngôn ngữ, ví dụ vi, en. Bỏ trống để tự nhận")
    s.add_argument("--model", default="small")
    return p


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for `edit_video.py`."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = build_parser()
    args = parser.parse_args(argv)
    editor = QuickVideoEditor()
    try:
        editor._ffmpeg_bin()
        args.func(editor, args)
    except QuickEditError as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        sys.exit(1)
