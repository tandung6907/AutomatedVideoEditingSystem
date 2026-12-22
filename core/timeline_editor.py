"""FFmpeg Multi-Track Manual Timeline Renderer, Waveform Extractor & Cover Generator.

Cloud-boot safe: imports only stdlib + lightweight project modules at top level.
"""

from __future__ import annotations

import array
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings
from core.media_tools import resolve_ffmpeg_bin
from core.quick_editor import (
    QuickEditError,
    QuickVideoEditor,
    esc_filter_path,
    find_default_unicode_font,
)
from schemas.timeline import (
    TimelineAudioTrack,
    TimelineClip,
    TimelineOverlayItem,
    TimelineRenderRequest,
    TimelineTextOverlay,
)

logger = logging.getLogger(__name__)

_SHORT_SIDE_MAP: dict[str, int] = {
    "540p": 540,
    "720p": 720,
    "1080p": 1080,
    "2k": 1440,
    "4k": 2160,
}

_RATIO_VALUES: dict[str, tuple[int, int]] = {
    "9:16": (9, 16),
    "16:9": (16, 9),
    "1:1": (1, 1),
    "4:5": (4, 5),
}

_QUALITY_CRF: dict[str, str] = {
    "low": "27",
    "medium": "22",
    "high": "18",
}

_FILTER_PRESETS: dict[str, list[str]] = {
    "none": [],
    "warm": ["colorbalance=rs=0.07:gs=0.02:bs=-0.07", "eq=saturation=1.12"],
    "cool": ["colorbalance=rs=-0.07:gs=0.01:bs=0.08", "eq=saturation=1.06"],
    "vivid": ["eq=contrast=1.12:saturation=1.35:brightness=0.02"],
    "cinematic": [
        "colorbalance=rs=0.05:gs=-0.01:bs=-0.06:rh=0.04:bh=0.03",
        "eq=contrast=1.16:saturation=0.88",
    ],
    "bw": ["hue=s=0", "eq=contrast=1.14"],
    "vintage": [
        "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
        "eq=contrast=0.95:brightness=0.02",
    ],
}


class TimelineEditorError(RuntimeError):
    """Raised when manual timeline rendering or media utility execution fails."""


class TimelineRenderCancelledError(TimelineEditorError):
    """Raised when a user cancels an in-progress manual timeline render."""


def validate_render_preflight(
    resolved_clips: dict[str, Path],
    output_path: Path,
    *,
    min_free_mb: int = 150,
) -> None:
    """Validate source clip existence and minimum free disk space before rendering."""
    for clip_id, clip_path in resolved_clips.items():
        if clip_path is None or not clip_path.is_file():
            raise TimelineEditorError(f"Không tìm thấy video nguồn cho clip '{clip_id}'.")

    check_dir = output_path.parent
    while not check_dir.exists() and check_dir != check_dir.parent:
        check_dir = check_dir.parent
    try:
        usage = shutil.disk_usage(check_dir)
        free_mb = usage.free / (1024 * 1024)
        if free_mb < min_free_mb:
            raise TimelineEditorError(
                f"Ổ đĩa không đủ dung lượng trống ({free_mb:.0f} MB < {min_free_mb} MB)."
            )
    except OSError:
        pass


def _even(value: float) -> int:
    iv = max(2, round(value))
    return iv if iv % 2 == 0 else iv + 1


def compute_target_resolution(aspect_ratio: str, resolution: str, *, preview: bool) -> tuple[int, int]:
    """Compute even (width, height) from aspect ratio and resolution tier."""
    rw, rh = _RATIO_VALUES.get(aspect_ratio, (9, 16))
    short_side = 540 if preview else _SHORT_SIDE_MAP.get(resolution, 1080)
    if rw <= rh:
        width = short_side
        height = short_side * (rh / rw)
    else:
        height = short_side
        width = short_side * (rw / rh)
    return _even(width), _even(height)


def _sanitize_hex_color(value: str, default: str = "#FFFFFF") -> str:
    raw = (value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", raw):
        return raw.upper()
    if re.fullmatch(r"[0-9a-fA-F]{6}", raw):
        return f"#{raw.upper()}"
    return default


def _hex_to_ffmpeg_color(value: str, default: str = "0x00FF00") -> str:
    return "0x" + _sanitize_hex_color(value, "#" + default.lstrip("0x#")).lstrip("#")


def _build_atempo_chain(speed: float) -> list[str]:
    """Build chained FFmpeg `atempo` filters supporting 0.25x .. 4.0x safely."""
    remaining = max(0.25, min(4.0, float(speed)))
    filters: list[str] = []
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    if abs(remaining - 1.0) > 1e-3:
        filters.append(f"atempo={remaining:.4f}")
    return filters


def _safe_filename_stem(raw_name: str | None, fallback: str) -> str:
    text = (raw_name or "").strip()
    if not text:
        return fallback
    text = re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", text)
    text = re.sub(r"[^a-zA-Z0-9_\-\s]+", "_", text).strip().strip("_")
    text = re.sub(r"\s+", "_", text)
    return text[:80] or fallback


class TimelineEditor:
    """Renders CapCut-style multi-track timelines with trim, VFX, PIP, text, audio & multi-format export."""

    def __init__(
        self,
        settings: Settings | None = None,
        quick_editor: QuickVideoEditor | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.quick_editor = quick_editor or QuickVideoEditor(settings=self.settings)

    def _run_ffmpeg(
        self,
        args: list[str],
        *,
        timeout: int = 360,
        cancel_event: threading.Event | None = None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise TimelineRenderCancelledError("Đã hủy render theo yêu cầu người dùng.")
        ffmpeg = resolve_ffmpeg_bin(self.settings)
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        deadline = time.monotonic() + max(10, int(timeout))
        try:
            while proc.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=2)
                    raise TimelineRenderCancelledError("Đã hủy render theo yêu cầu người dùng.")
                if time.monotonic() > deadline:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=2)
                    raise TimelineEditorError(f"FFmpeg quá thời gian chờ ({timeout}s).")
                time.sleep(0.15)
            _stdout, stderr = proc.communicate(timeout=5)
        except TimelineEditorError:
            raise
        except Exception as exc:
            try:
                proc.kill()
            except OSError:
                pass
            raise TimelineEditorError(f"Lỗi thực thi FFmpeg: {exc}") from exc

        if proc.returncode != 0:
            err_tail = ((stderr or "") + " " + (_stdout or "")).strip()[-900:]
            raise TimelineEditorError(f"Lỗi FFmpeg khi render timeline: {err_tail or 'unknown error'}")

    def _probe_info(self, path: Path) -> dict[str, Any]:
        try:
            return self.quick_editor.info(path)
        except QuickEditError as exc:
            raise TimelineEditorError(f"Không đọc được thông số media '{path.name}': {exc}") from exc

    def _resolve_font_path(self, font_name: str) -> str | None:
        cleaned = (font_name or "").strip()
        if cleaned:
            fonts_dir = self.settings.assets_dir / "fonts"
            cand = (fonts_dir / Path(cleaned).name).resolve()
            if cand.is_file() and cand.is_relative_to(fonts_dir.resolve()):
                return str(cand)
            if fonts_dir.is_dir():
                for entry in fonts_dir.iterdir():
                    if entry.is_file() and entry.stem.lower() == cleaned.lower():
                        return str(entry.resolve())
            sys_candidates = [
                Path(f"C:/Windows/Fonts/{cleaned}"),
                Path(f"C:/Windows/Fonts/{cleaned}.ttf"),
                Path(f"C:/Windows/Fonts/{cleaned}.otf"),
            ]
            for sc in sys_candidates:
                if sc.is_file():
                    return str(sc)
        return find_default_unicode_font(self.settings.assets_dir)

    def _build_color_and_vfx_filters(
        self,
        clip: TimelineClip,
        *,
        lut_file: Path | None = None,
    ) -> list[str]:
        parts: list[str] = []
        if clip.rotation == 90:
            parts.append("transpose=1")
        elif clip.rotation == 180:
            parts.append("transpose=1,transpose=1")
        elif clip.rotation == 270:
            parts.append("transpose=2")

        if clip.flip_h:
            parts.append("hflip")

        parts.extend(_FILTER_PRESETS.get(clip.filter_preset, []))

        if abs(clip.temperature) > 1e-3:
            t = max(-0.5, min(0.5, float(clip.temperature)))
            parts.append(f"colorbalance=rs={t:.3f}:bs={-t:.3f}")

        if (
            abs(clip.brightness) > 1e-3
            or abs(clip.contrast - 1.0) > 1e-3
            or abs(clip.saturation - 1.0) > 1e-3
        ):
            parts.append(
                f"eq=brightness={clip.brightness:.3f}:contrast={clip.contrast:.3f}:saturation={clip.saturation:.3f}"
            )

        if clip.sharpen > 1e-3:
            parts.append(f"unsharp=5:5:{float(clip.sharpen):.2f}")

        if lut_file is not None and lut_file.is_file():
            parts.append(f"lut3d='{esc_filter_path(lut_file)}'")

        if clip.vignette:
            parts.append("vignette=PI/4")

        if clip.film_grain > 0.5:
            parts.append(f"noise=alls={min(30, round(clip.film_grain))}:allf=t")

        return parts

    def _build_zoom_pan_shake_filters(self, clip: TimelineClip, width: int, height: int) -> list[str]:
        has_zoom = clip.zoom > 1.001
        has_pan = abs(clip.pan_x) > 0.1 or abs(clip.pan_y) > 0.1
        if not has_zoom and not has_pan and not clip.shake:
            return []

        base_z = max(1.0, float(clip.zoom))
        eff_z = base_z * (1.06 if clip.shake else 1.0)
        if has_pan and eff_z < 1.08:
            eff_z = 1.08
        zw = _even(width * eff_z)
        zh = _even(height * eff_z)
        max_dx = max(0, zw - width)
        max_dy = max(0, zh - height)
        px_ratio = max(0.0, min(1.0, (float(clip.pan_x) + 50.0) / 100.0))
        py_ratio = max(0.0, min(1.0, (float(clip.pan_y) + 50.0) / 100.0))

        if clip.shake:
            amp_x = max(2, int(max_dx * 0.25))
            amp_y = max(2, int(max_dy * 0.25))
            cx_base = max(amp_x, min(max_dx - amp_x, int(max_dx * px_ratio)))
            cy_base = max(amp_y, min(max_dy - amp_y, int(max_dy * py_ratio)))
            x_expr = f"'{cx_base}+{amp_x}*sin(t*28)'"
            y_expr = f"'{cy_base}+{amp_y}*cos(t*23)'"
            return [f"scale={zw}:{zh}", f"crop={width}:{height}:{x_expr}:{y_expr}"]

        cx = int(max_dx * px_ratio)
        cy = int(max_dy * py_ratio)
        return [f"scale={zw}:{zh}", f"crop={width}:{height}:{cx}:{cy}"]

    def _normalize_clip(
        self,
        clip: TimelineClip,
        source_path: Path,
        out_path: Path,
        *,
        width: int,
        height: int,
        fit_mode: str,
        fps: int,
        has_audio: bool,
        lut_file: Path | None = None,
        timeout: int = 360,
        cancel_event: threading.Event | None = None,
    ) -> float:
        raw_dur = max(0.05, float(clip.end_sec) - float(clip.start_sec))
        out_dur = max(0.05, raw_dur / max(0.25, float(clip.speed)))
        color_vfx = self._build_color_and_vfx_filters(clip, lut_file=lut_file)
        zoom_pan = self._build_zoom_pan_shake_filters(clip, width, height)

        if clip.freeze_frame:
            # Extract single frame and hold it for `out_dur` with silent stereo audio
            vf_parts = [
                *color_vfx,
                f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
                if fit_mode != "pad"
                else f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
                *zoom_pan,
                f"fps={fps},setsar=1,format=yuv420p",
            ]
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                frame_png = Path(tf.name)
            try:
                self._run_ffmpeg([
                    "-ss", f"{clip.start_sec:.3f}",
                    "-i", str(source_path),
                    "-frames:v", "1",
                    str(frame_png),
                ], timeout=timeout, cancel_event=cancel_event)
                self._run_ffmpeg([
                    "-loop", "1",
                    "-t", f"{out_dur:.3f}",
                    "-i", str(frame_png),
                    "-f", "lavfi",
                    "-t", f"{out_dur:.3f}",
                    "-i", "anullsrc=r=44100:cl=stereo",
                    "-vf", ",".join(vf_parts),
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-t", f"{out_dur:.3f}",
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-crf", "18",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-ar", "44100",
                    "-ac", "2",
                    str(out_path),
                ], timeout=timeout, cancel_event=cancel_event)
            finally:
                frame_png.unlink(missing_ok=True)
            probed = self._probe_info(out_path)
            return float(probed.get("duration_sec") or out_dur)

        use_source_audio = has_audio and (not clip.muted) and clip.volume > 1e-3
        args: list[str] = [
            "-ss", f"{clip.start_sec:.3f}",
            "-t", f"{raw_dur:.3f}",
            "-i", str(source_path),
        ]

        pre_vf = [f"setpts=(PTS-STARTPTS)/{clip.speed:.4f}" if abs(clip.speed - 1.0) > 1e-3 else "setpts=PTS-STARTPTS"]
        pre_vf.extend(color_vfx)
        post_vf = [*zoom_pan]
        if clip.reverse:
            post_vf.append("reverse")
        post_vf.append(f"fps={fps},setsar=1,format=yuv420p")

        use_complex = clip.chroma_key_enabled or fit_mode == "blur_bg"
        if use_complex:
            fc_parts: list[str] = []
            if clip.chroma_key_enabled:
                ck_hex = _hex_to_ffmpeg_color(clip.chroma_key_color, "0x00FF00")
                bg_hex = _hex_to_ffmpeg_color(clip.chroma_key_bg_color, "0x111827")
                sim = max(0.05, min(0.6, float(clip.chroma_key_similarity)))
                args.extend([
                    "-f", "lavfi",
                    "-t", f"{out_dur:.3f}",
                    "-i", f"color=c={bg_hex}:s={width}x{height}:r={fps}",
                ])
                bg_idx = 1
                a_src_idx = 2
                fit_fg = (
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease"
                    if fit_mode in ("pad", "blur_bg")
                    else f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
                )
                fc_parts.append(f"[0:v]{','.join(pre_vf)},{fit_fg},chromakey={ck_hex}:{sim:.2f}:0.12[fgck]")
                fc_parts.append(f"[{bg_idx}:v][fgck]overlay=(W-w)/2:(H-h)/2:shortest=1,{','.join(post_vf)}[vout]")
            else:
                a_src_idx = 1
                fc_parts.append(f"[0:v]{','.join(pre_vf)},split[bgraw][fgraw]")
                fc_parts.append(
                    f"[bgraw]scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},gblur=sigma=22[bgblur]"
                )
                fc_parts.append(f"[fgraw]scale={width}:{height}:force_original_aspect_ratio=decrease[fgfit]")
                fc_parts.append(f"[bgblur][fgfit]overlay=(W-w)/2:(H-h)/2,{','.join(post_vf)}[vout]")

            if use_source_audio:
                af_parts = _build_atempo_chain(clip.speed)
                if abs(clip.volume - 1.0) > 1e-3:
                    af_parts.append(f"volume={clip.volume:.3f}")
                af_parts.extend([
                    "aresample=44100",
                    "aformat=sample_fmts=fltp:channel_layouts=stereo",
                    f"apad=whole_dur={out_dur:.3f}",
                    f"atrim=0:{out_dur:.3f}",
                    "asetpts=PTS-STARTPTS",
                ])
                if clip.reverse:
                    af_parts.append("areverse")
                fc_parts.append(f"[0:a]{','.join(af_parts)}[aout]")
            else:
                args.extend(["-f", "lavfi", "-t", f"{out_dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"])
                fc_parts.append(f"[{a_src_idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[aout]")

            args.extend([
                "-filter_complex", ";".join(fc_parts),
                "-map", "[vout]",
                "-map", "[aout]",
            ])
        else:
            fit_filter = (
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black"
                if fit_mode == "pad"
                else f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
            )
            vf = ",".join([*pre_vf, fit_filter, *post_vf])
            if use_source_audio:
                af_parts = _build_atempo_chain(clip.speed)
                if abs(clip.volume - 1.0) > 1e-3:
                    af_parts.append(f"volume={clip.volume:.3f}")
                af_parts.extend([
                    "aresample=44100",
                    "aformat=sample_fmts=fltp:channel_layouts=stereo",
                    f"apad=whole_dur={out_dur:.3f}",
                    f"atrim=0:{out_dur:.3f}",
                    "asetpts=PTS-STARTPTS",
                ])
                if clip.reverse:
                    af_parts.append("areverse")
                args.extend([
                    "-vf", vf,
                    "-af", ",".join(af_parts),
                    "-map", "0:v:0",
                    "-map", "0:a:0",
                ])
            else:
                args.extend([
                    "-f", "lavfi",
                    "-t", f"{out_dur:.3f}",
                    "-i", "anullsrc=r=44100:cl=stereo",
                    "-vf", vf,
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                ])

        args.extend([
            "-t", f"{out_dur:.3f}",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "44100",
            "-ac", "2",
            str(out_path),
        ])
        self._run_ffmpeg(args, timeout=timeout, cancel_event=cancel_event)
        probed = self._probe_info(out_path)
        return float(probed.get("duration_sec") or out_dur)

    def _compose_split_screen(
        self,
        seg_a: Path,
        dur_a: float,
        seg_b: Path,
        dur_b: float,
        *,
        mode: str,
        width: int,
        height: int,
        out_path: Path,
        timeout: int = 360,
        cancel_event: threading.Event | None = None,
    ) -> float:
        half_w = _even(width / 2)
        half_h = _even(height / 2)
        target_dur = max(dur_a, dur_b)
        if mode == "vertical":
            fc = (
                f"[0:v]scale={width}:{half_h}:force_original_aspect_ratio=increase,crop={width}:{half_h}[v0];"
                f"[1:v]scale={width}:{half_h}:force_original_aspect_ratio=increase,crop={width}:{half_h}[v1];"
                f"[v0][v1]vstack=inputs=2,scale={width}:{height}[vout];"
                f"[0:a][1:a]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )
        else:
            fc = (
                f"[0:v]scale={half_w}:{height}:force_original_aspect_ratio=increase,crop={half_w}:{height}[v0];"
                f"[1:v]scale={half_w}:{height}:force_original_aspect_ratio=increase,crop={half_w}:{height}[v1];"
                f"[v0][v1]hstack=inputs=2,scale={width}:{height}[vout];"
                f"[0:a][1:a]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )
        self._run_ffmpeg([
            "-i", str(seg_a),
            "-i", str(seg_b),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-map", "[aout]",
            "-t", f"{target_dur:.3f}",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "44100",
            "-ac", "2",
            str(out_path),
        ], timeout=timeout, cancel_event=cancel_event)
        probed = self._probe_info(out_path)
        return float(probed.get("duration_sec") or target_dur)

    def _join_clips(
        self,
        segment_paths: list[Path],
        segment_durs: list[float],
        clips: list[TimelineClip],
        work_dir: Path,
        *,
        split_screen: str = "none",
        width: int = 1080,
        height: int = 1920,
        timeout: int = 360,
        cancel_event: threading.Event | None = None,
    ) -> tuple[Path, float]:
        if split_screen in ("horizontal", "vertical") and len(segment_paths) >= 2:
            split_path = work_dir / "split_first_two.mp4"
            split_dur = self._compose_split_screen(
                segment_paths[0],
                segment_durs[0],
                segment_paths[1],
                segment_durs[1],
                mode=split_screen,
                width=width,
                height=height,
                out_path=split_path,
                timeout=timeout,
                cancel_event=cancel_event,
            )
            segment_paths = [split_path, *segment_paths[2:]]
            segment_durs = [split_dur, *segment_durs[2:]]
            clips = [clips[0], *clips[2:]]

        if len(segment_paths) == 1:
            return segment_paths[0], segment_durs[0]

        has_transitions = any(
            clips[i].transition_in != "none" and segment_durs[i - 1] >= 0.3 and segment_durs[i] >= 0.3
            for i in range(1, len(clips))
        )
        joined_path = work_dir / "joined.mp4"

        if not has_transitions:
            list_file = work_dir / "concat_list.txt"
            lines = [
                f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'"
                for p in segment_paths
            ]
            list_file.write_text("\n".join(lines), encoding="utf-8")
            self._run_ffmpeg([
                "-f", "concat",
                "-safe", "0",
                "-i", str(list_file),
                "-c", "copy",
                str(joined_path),
            ], timeout=timeout, cancel_event=cancel_event)
            probed = self._probe_info(joined_path)
            return joined_path, float(probed.get("duration_sec") or sum(segment_durs))

        inputs: list[str] = []
        for seg_p in segment_paths:
            inputs.extend(["-i", str(seg_p)])

        filter_parts: list[str] = []
        cur_v = "0:v"
        cur_a = "0:a"
        cur_dur = segment_durs[0]

        for idx in range(1, len(segment_paths)):
            clip = clips[idx]
            nxt_dur = segment_durs[idx]
            trans_name = clip.transition_in
            next_v = f"v{idx}"
            next_a = f"a{idx}"

            if trans_name != "none" and cur_dur >= 0.3 and nxt_dur >= 0.3:
                d = min(float(clip.transition_duration_sec), cur_dur * 0.4, nxt_dur * 0.4)
                d = max(0.1, round(d, 3))
                offset = max(0.0, round(cur_dur - d, 3))
                filter_parts.append(
                    f"[{cur_v}][{idx}:v]xfade=transition={trans_name}:duration={d:.3f}:offset={offset:.3f}[{next_v}]"
                )
                filter_parts.append(
                    f"[{cur_a}][{idx}:a]acrossfade=d={d:.3f}:c1=tri:c2=tri[{next_a}]"
                )
                cur_dur = cur_dur + nxt_dur - d
            else:
                filter_parts.append(f"[{cur_v}][{cur_a}][{idx}:v][{idx}:a]concat=n=2:v=1:a=1[{next_v}][{next_a}]")
                cur_dur = cur_dur + nxt_dur

            cur_v = next_v
            cur_a = next_a

        self._run_ffmpeg([
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{cur_v}]",
            "-map", f"[{cur_a}]",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "44100",
            "-ac", "2",
            str(joined_path),
        ], timeout=timeout, cancel_event=cancel_event)
        probed = self._probe_info(joined_path)
        return joined_path, float(probed.get("duration_sec") or cur_dur)

    def _build_drawtext_filters(
        self,
        overlays: list[TimelineTextOverlay],
        *,
        work_dir: Path,
        font_scale: float,
        total_dur: float | None = None,
    ) -> list[str]:
        if not overlays:
            return []
        filters: list[str] = []

        for idx, ov in enumerate(overlays):
            if total_dur is not None and float(ov.start_sec) >= total_dur:
                continue
            text_val = (ov.text or "").replace("\r\n", "\n").strip()
            if not text_val:
                continue
            font_path = self._resolve_font_path(ov.font_name)
            font_opt = f":fontfile='{esc_filter_path(font_path)}'" if font_path else ""
            txt_file = work_dir / f"overlay_{idx:03d}.txt"
            txt_file.write_text(text_val, encoding="utf-8")
            esc_txt = esc_filter_path(txt_file)
            fg = _sanitize_hex_color(ov.color, "#FFFFFF")
            bg = _sanitize_hex_color(ov.bg_color, "#000000")
            sc = _sanitize_hex_color(ov.stroke_color, "#000000")
            fsize = max(12, round(int(ov.font_size) * font_scale))

            base_x = f"w*{ov.x_pct / 100.0:.4f}-text_w/2"
            if ov.align == "left":
                base_x = f"w*{ov.x_pct / 100.0:.4f}"
            elif ov.align == "right":
                base_x = f"w*{ov.x_pct / 100.0:.4f}-text_w"
            base_y = f"h*{ov.y_pct / 100.0:.4f}-text_h/2"

            s = float(ov.start_sec)
            e = float(ov.end_sec)
            alpha_part = ""
            x_expr = base_x
            y_expr = base_y

            if ov.animation == "fade":
                alpha_part = f":alpha='if(lt(t-{s:.3f}\\,0.3)\\,(t-{s:.3f})/0.3\\,if(lt({e:.3f}-t\\,0.3)\\,({e:.3f}-t)/0.3\\,1))'"
            elif ov.animation == "slide_up":
                y_expr = f"'{base_y}+if(lt(t-{s:.3f}\\,0.35)\\,(1-(t-{s:.3f})/0.35)*{round(55 * font_scale)}\\,0)'"
            elif ov.animation == "slide_left":
                x_expr = f"'{base_x}+if(lt(t-{s:.3f}\\,0.35)\\,(1-(t-{s:.3f})/0.35)*{round(85 * font_scale)}\\,0)'"
            elif ov.animation == "pop":
                alpha_part = f":alpha='if(lt(t-{s:.3f}\\,0.18)\\,(t-{s:.3f})/0.18\\,1)'"
                y_expr = f"'{base_y}-if(lt(t-{s:.3f}\\,0.22)\\,sin((t-{s:.3f})/0.22*3.14159)*{round(22 * font_scale)}\\,0)'"

            box_part = ""
            if ov.bg_opacity > 0.01:
                pad_px = max(5, round(12 * font_scale))
                box_part = f":box=1:boxcolor={bg}@{ov.bg_opacity:.2f}:boxborderw={pad_px}"

            stroke_part = ""
            if ov.stroke_width > 0:
                sw = max(1, round(int(ov.stroke_width) * font_scale))
                stroke_part = f":borderw={sw}:bordercolor={sc}"

            shadow_part = ":shadowx=2:shadowy=2:shadowcolor=black@0.65" if ov.shadow else ""

            filters.append(
                f"drawtext=textfile='{esc_txt}'{font_opt}:fontsize={fsize}:fontcolor={fg}"
                f":x={x_expr}:y={y_expr}{box_part}{stroke_part}{shadow_part}{alpha_part}"
                f":enable='between(t,{s:.3f},{e:.3f})'"
            )
        return filters

    def _finalize_timeline(
        self,
        joined_path: Path,
        total_dur: float,
        *,
        width: int,
        height: int,
        pip_overlays: list[TimelineOverlayItem],
        resolved_overlay_paths: dict[str, Path],
        text_overlays: list[TimelineTextOverlay],
        audio_tracks: list[TimelineAudioTrack],
        resolved_audio_paths: dict[str, Path],
        work_dir: Path,
        output_path: Path,
        preview: bool,
        quality: str,
        codec: str,
        output_format: str,
        timeout: int = 360,
        cancel_event: threading.Event | None = None,
    ) -> None:
        font_scale = max(0.35, min(width, height) / 1080.0)
        drawtext_filters = self._build_drawtext_filters(
            text_overlays, work_dir=work_dir, font_scale=font_scale, total_dur=total_dur
        )
        crf = "23" if preview else _QUALITY_CRF.get(quality, "18")
        preset = "ultrafast" if preview else ("veryfast" if quality == "low" else "medium")

        valid_audio: list[TimelineAudioTrack] = []
        for tr in audio_tracks:
            if float(tr.start_sec) >= total_dur:
                continue
            p = resolved_audio_paths.get(tr.id)
            if p is None or not p.is_file() or tr.volume <= 1e-3:
                continue
            try:
                if bool(self._probe_info(p).get("has_audio", False)):
                    valid_audio.append(tr)
            except TimelineEditorError:
                continue

        valid_pip = [
            ov for ov in pip_overlays
            if float(ov.start_sec) < total_dur
            and (ov.kind == "blur" or (ov.id in resolved_overlay_paths and resolved_overlay_paths[ov.id].is_file()))
        ]

        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_stem = f".{output_path.stem}.{uuid.uuid4().hex[:8]}"

        # Intermediate MP4 if converting to GIF / MP3 / WAV
        target_mp4 = output_path if output_format == "mp4" else (work_dir / "composed.mp4")
        tmp_mp4 = target_mp4.with_name(f"{tmp_stem}.tmp.mp4") if output_format == "mp4" else target_mp4
        tmp_final = output_path.with_name(f"{tmp_stem}{output_path.suffix}")

        try:
            if not valid_pip and not drawtext_filters and not valid_audio and output_format == "mp4" and codec == "h264" and preview:
                shutil.copy2(joined_path, tmp_mp4)
                os.replace(tmp_mp4, output_path)
                return

            args: list[str] = ["-i", str(joined_path)]
            filter_parts: list[str] = []
            next_input_idx = 1
            cur_v = "0:v"

            # Apply PIP image/video and Blur/Mosaic censor overlays
            for i, ov in enumerate(valid_pip):
                out_lbl = f"ov{i}"
                if ov.kind == "blur":
                    bw = max(12, _even(width * ov.width_pct / 100.0))
                    bh = max(12, _even(height * ov.height_pct / 100.0))
                    bx = max(0, min(width - bw, round(width * ov.x_pct / 100.0 - bw / 2.0)))
                    by = max(0, min(height - bh, round(height * ov.y_pct / 100.0 - bh / 2.0)))
                    rad = max(4, min(40, int(ov.blur_strength)))
                    filter_parts.append(f"[{cur_v}]split[bbase{i}][breg{i}]")
                    filter_parts.append(f"[breg{i}]crop={bw}:{bh}:{bx}:{by},boxblur={rad}:2[bblur{i}]")
                    filter_parts.append(
                        f"[bbase{i}][bblur{i}]overlay={bx}:{by}:enable='between(t,{ov.start_sec:.3f},{ov.end_sec:.3f})'[{out_lbl}]"
                    )
                else:
                    ov_path = resolved_overlay_paths[ov.id]
                    if ov.kind == "image":
                        args.extend(["-loop", "1", "-t", f"{max(0.2, total_dur):.3f}", "-i", str(ov_path)])
                    else:
                        args.extend(["-i", str(ov_path)])
                    in_idx = next_input_idx
                    next_input_idx += 1
                    ow = max(16, _even(width * ov.width_pct / 100.0))
                    ov_chain = [f"scale={ow}:-2"]
                    if ov.kind == "video":
                        ov_chain.insert(0, f"setpts=PTS-STARTPTS+{ov.start_sec:.3f}/TB")
                    if ov.opacity < 0.99:
                        ov_chain.append(f"format=rgba,colorchannelmixer=aa={ov.opacity:.2f}")
                    filter_parts.append(f"[{in_idx}:v]{','.join(ov_chain)}[pipsrc{i}]")
                    filter_parts.append(
                        f"[{cur_v}][pipsrc{i}]overlay=x=W*{ov.x_pct / 100.0:.4f}-w/2:"
                        f"y=H*{ov.y_pct / 100.0:.4f}-h/2:"
                        f"enable='between(t,{ov.start_sec:.3f},{ov.end_sec:.3f})':eof_action=pass[{out_lbl}]"
                    )
                cur_v = out_lbl

            if drawtext_filters:
                filter_parts.append(f"[{cur_v}]{','.join(drawtext_filters)}[vtext]")
                cur_v = "vtext"

            v_map = f"[{cur_v}]" if cur_v != "0:v" else "0:v:0"

            if valid_audio:
                duck_count = sum(1 for tr in valid_audio if tr.ducking)
                if duck_count > 0:
                    split_labels = [f"main_mix"] + [f"sc_ref{k}" for k in range(duck_count)]
                    filter_parts.append(
                        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                        f"asplit={duck_count + 1}" + "".join(f"[{lbl}]" for lbl in split_labels)
                    )
                    mix_labels = ["[main_mix]"]
                else:
                    filter_parts.append(
                        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[main_mix]"
                    )
                    mix_labels = ["[main_mix]"]

                sc_idx = 0
                for i, track in enumerate(valid_audio, start=1):
                    audio_path = resolved_audio_paths[track.id]
                    if track.loop:
                        args.extend(["-stream_loop", "-1"])
                    args.extend(["-i", str(audio_path)])
                    in_idx = next_input_idx
                    next_input_idx += 1

                    clip_dur = (
                        min(float(track.duration_sec), max(0.05, total_dur - track.start_sec))
                        if track.duration_sec is not None
                        else max(0.05, total_dur - track.start_sec)
                    )
                    af_chain = [
                        f"atrim=start={track.trim_start_sec:.3f}:duration={clip_dur:.3f}",
                        "asetpts=PTS-STARTPTS",
                        "aresample=44100",
                        "aformat=sample_fmts=fltp:channel_layouts=stereo",
                        f"volume={track.volume:.3f}",
                    ]
                    if track.fade_in_sec > 0.05:
                        fi = min(float(track.fade_in_sec), clip_dur * 0.4)
                        af_chain.append(f"afade=t=in:st=0:d={fi:.3f}")
                    if track.fade_out_sec > 0.05:
                        fo = min(float(track.fade_out_sec), clip_dur * 0.4)
                        fs = max(0.0, clip_dur - fo)
                        af_chain.append(f"afade=t=out:st={fs:.3f}:d={fo:.3f}")
                    if track.start_sec > 0.01:
                        delay_ms = round(track.start_sec * 1000)
                        af_chain.append(f"adelay={delay_ms}|{delay_ms}")

                    raw_lbl = f"bgmraw{i}"
                    lbl = f"bgm{i}"
                    if track.ducking:
                        ref_lbl = f"sc_ref{sc_idx}"
                        sc_idx += 1
                        filter_parts.append(f"[{in_idx}:a]{','.join(af_chain)}[{raw_lbl}]")
                        filter_parts.append(
                            f"[{raw_lbl}][{ref_lbl}]sidechaincompress=threshold=0.04:ratio=6:attack=25:release=350[{lbl}]"
                        )
                    else:
                        filter_parts.append(f"[{in_idx}:a]{','.join(af_chain)}[{lbl}]")
                    mix_labels.append(f"[{lbl}]")

                filter_parts.append(
                    f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:"
                    "dropout_transition=2:normalize=0,alimiter=limit=0.95[aout]"
                )
                a_map = "[aout]"
            else:
                a_map = "0:a:0"

            if filter_parts:
                args.extend(["-filter_complex", ";".join(filter_parts)])

            vcodec_args = ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p"]
            if codec == "h265" and output_format == "mp4":
                vcodec_args = ["-c:v", "libx265", "-preset", preset, "-crf", crf, "-tag:v", "hvc1", "-pix_fmt", "yuv420p"]

            encode_cmd = [
                *args,
                "-map", v_map,
                "-map", a_map,
                *vcodec_args,
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                "-t", f"{max(0.2, total_dur):.3f}",
                str(tmp_mp4),
            ]
            try:
                self._run_ffmpeg(encode_cmd, timeout=timeout, cancel_event=cancel_event)
            except TimelineRenderCancelledError:
                raise
            except TimelineEditorError:
                if codec != "h265":
                    raise
                logger.warning("libx265 unavailable, falling back to libx264")
                fallback_cmd = [
                    *args,
                    "-map", v_map,
                    "-map", a_map,
                    "-c:v", "libx264",
                    "-preset", preset,
                    "-crf", crf,
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-movflags", "+faststart",
                    "-t", f"{max(0.2, total_dur):.3f}",
                    str(tmp_mp4),
                ]
                self._run_ffmpeg(fallback_cmd, timeout=timeout, cancel_event=cancel_event)

            if output_format == "mp4":
                os.replace(tmp_mp4, output_path)
            elif output_format == "gif":
                gif_w = min(480, width)
                self._run_ffmpeg([
                    "-i", str(tmp_mp4),
                    "-vf", f"fps=12,scale={gif_w}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
                    str(tmp_final),
                ], timeout=timeout, cancel_event=cancel_event)
                os.replace(tmp_final, output_path)
            elif output_format == "mp3":
                self._run_ffmpeg([
                    "-i", str(tmp_mp4),
                    "-vn", "-c:a", "libmp3lame", "-b:a", "192k",
                    str(tmp_final),
                ], timeout=timeout, cancel_event=cancel_event)
                os.replace(tmp_final, output_path)
            elif output_format == "wav":
                self._run_ffmpeg([
                    "-i", str(tmp_mp4),
                    "-vn", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2",
                    str(tmp_final),
                ], timeout=timeout, cancel_event=cancel_event)
                os.replace(tmp_final, output_path)
        finally:
            if output_format == "mp4":
                tmp_mp4.unlink(missing_ok=True)
            tmp_final.unlink(missing_ok=True)

    def render_timeline(
        self,
        request: TimelineRenderRequest,
        resolved_clip_paths: dict[str, Path],
        resolved_audio_paths: dict[str, Path],
        output_path: Path,
        *,
        resolved_overlay_paths: dict[str, Path] | None = None,
        resolved_lut_paths: dict[str, Path] | None = None,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[float, str], None] | None = None,
    ) -> dict[str, Any]:
        """Render the complete manual multi-track timeline to `output_path`."""
        def _emit(pct: float, msg: str) -> None:
            if progress_cb is not None:
                try:
                    progress_cb(max(0.0, min(100.0, round(pct, 1))), msg)
                except Exception:
                    pass

        validate_render_preflight(resolved_clip_paths, output_path, min_free_mb=150)
        expected_total = sum(
            max(0.05, (c.end_sec - c.start_sec) / max(0.25, c.speed))
            for c in request.clips
        )
        dyn_timeout = max(360, int(expected_total * 12 + 180))
        _emit(5.0, "Đang kiểm tra tài nguyên & chuẩn bị render...")

        width, height = compute_target_resolution(
            request.target_aspect_ratio,
            request.resolution,
            preview=request.preview,
        )
        overlay_map = resolved_overlay_paths or {}
        lut_map = resolved_lut_paths or {}

        with tempfile.TemporaryDirectory(prefix="framemint_tl_") as tmp:
            work_dir = Path(tmp)
            source_audio_cache: dict[Path, bool] = {}
            segment_paths: list[Path] = []
            segment_durs: list[float] = []
            total_clips = max(1, len(request.clips))

            for idx, clip in enumerate(request.clips):
                if cancel_event is not None and cancel_event.is_set():
                    raise TimelineRenderCancelledError("Đã hủy render theo yêu cầu người dùng.")
                src = resolved_clip_paths.get(clip.id)
                if src is None or not src.is_file():
                    raise TimelineEditorError(f"Không tìm thấy video nguồn cho clip '{clip.id}'.")
                if src not in source_audio_cache:
                    info = self._probe_info(src)
                    source_audio_cache[src] = bool(info.get("has_audio", False))

                _emit(15.0 + (idx / total_clips) * 50.0, f"Đang xử lý clip {idx + 1}/{total_clips}...")
                seg_out = work_dir / f"seg_{idx:03d}.mp4"
                seg_dur = self._normalize_clip(
                    clip,
                    src,
                    seg_out,
                    width=width,
                    height=height,
                    fit_mode=request.fit_mode,
                    fps=request.fps,
                    has_audio=source_audio_cache[src],
                    lut_file=lut_map.get(clip.id),
                    timeout=dyn_timeout,
                    cancel_event=cancel_event,
                )
                segment_paths.append(seg_out)
                segment_durs.append(seg_dur)

            _emit(75.0, "Đang nối các đoạn video & hiệu ứng chuyển cảnh...")
            joined_path, total_dur = self._join_clips(
                segment_paths,
                segment_durs,
                request.clips,
                work_dir,
                split_screen=request.split_screen,
                width=width,
                height=height,
                timeout=dyn_timeout,
                cancel_event=cancel_event,
            )
            _emit(85.0, "Đang ghép chữ, lớp phủ, âm thanh & xuất file...")
            self._finalize_timeline(
                joined_path,
                total_dur,
                width=width,
                height=height,
                pip_overlays=request.overlays,
                resolved_overlay_paths=overlay_map,
                text_overlays=request.text_overlays,
                audio_tracks=request.audio_tracks,
                resolved_audio_paths=resolved_audio_paths,
                work_dir=work_dir,
                output_path=output_path,
                preview=request.preview,
                quality=request.quality,
                codec=request.codec,
                output_format=request.output_format,
                timeout=dyn_timeout,
                cancel_event=cancel_event,
            )
            _emit(95.0, "Đang hoàn tất thông số file đầu ra...")

        size_bytes = output_path.stat().st_size if output_path.is_file() else 0
        out_w, out_h, out_dur = width, height, total_dur
        if request.output_format in ("mp4", "gif"):
            try:
                final_info = self._probe_info(output_path)
                out_w = int(final_info.get("width") or width)
                out_h = int(final_info.get("height") or height)
                out_dur = float(final_info.get("duration_sec") or total_dur)
            except TimelineEditorError:
                pass
        else:
            out_w, out_h = 0, 0
            try:
                out_dur = float(self._probe_info(output_path).get("duration_sec") or total_dur)
            except TimelineEditorError:
                pass

        return {
            "output_path": str(output_path),
            "filename": output_path.name,
            "width": out_w,
            "height": out_h,
            "duration_sec": round(out_dur, 3),
            "clip_count": len(request.clips),
            "overlay_count": len(request.overlays),
            "text_count": len(request.text_overlays),
            "audio_track_count": len(request.audio_tracks),
            "output_format": request.output_format,
            "size_bytes": size_bytes,
        }

        # Note: emit(100.0) handled by caller after DB logging / completion

    def generate_filmstrip(
        self,
        video_path: Path,
        cache_dir: Path,
        *,
        frames: int = 10,
        thumb_height: int = 56,
    ) -> Path:
        """Generate or reuse a cached horizontal JPEG filmstrip for timeline clip previews."""
        if not video_path.is_file():
            raise TimelineEditorError(f"Không tìm thấy video: {video_path}")
        safe_frames = max(2, min(20, int(frames)))
        safe_height = max(32, min(120, int(thumb_height)))
        stat = video_path.stat()
        key_raw = f"{video_path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{safe_frames}|{safe_height}"
        key = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()[:20]

        cache_dir.mkdir(parents=True, exist_ok=True)
        dest = cache_dir / f"strip_{key}.jpg"
        if dest.is_file() and dest.stat().st_size > 0:
            return dest

        info = self._probe_info(video_path)
        dur = max(0.5, float(info.get("duration_sec") or 1.0))
        sample_fps = max(0.05, safe_frames / dur)

        tmp_dest = dest.with_name(f".{dest.stem}.{uuid.uuid4().hex[:6]}.jpg")
        try:
            self._run_ffmpeg(
                [
                    "-i", str(video_path),
                    "-vf", f"fps={sample_fps:.4f},scale=-2:{safe_height},tile={safe_frames}x1",
                    "-frames:v", "1",
                    "-q:v", "6",
                    str(tmp_dest),
                ],
                timeout=60,
            )
            if not tmp_dest.is_file() or tmp_dest.stat().st_size == 0:
                raise TimelineEditorError("FFmpeg không xuất được filmstrip thumbnail.")
            os.replace(tmp_dest, dest)
        finally:
            tmp_dest.unlink(missing_ok=True)
        return dest

    def extract_waveform(
        self,
        media_path: Path,
        cache_dir: Path,
        *,
        bins: int = 240,
    ) -> dict[str, Any]:
        """Extract normalized audio peak amplitudes `[0..1]` for real timeline waveform rendering."""
        if not media_path.is_file():
            raise TimelineEditorError(f"Không tìm thấy file media: {media_path}")
        safe_bins = max(32, min(600, int(bins)))
        stat = media_path.stat()
        key_raw = f"wf|{media_path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}|{safe_bins}"
        key = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()[:20]

        cache_dir.mkdir(parents=True, exist_ok=True)
        dest = cache_dir / f"wf_{key}.json"
        if dest.is_file() and dest.stat().st_size > 0:
            try:
                return json.loads(dest.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass

        info = self._probe_info(media_path)
        dur = float(info.get("duration_sec") or 0.0)
        has_audio = bool(info.get("has_audio", False))
        if not has_audio:
            payload = {"peaks": [0.0] * safe_bins, "duration_sec": round(dur, 3), "has_audio": False}
            dest.write_text(json.dumps(payload), encoding="utf-8")
            return payload

        ffmpeg = resolve_ffmpeg_bin(self.settings)
        proc = subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error",
                "-i", str(media_path),
                "-vn", "-ac", "1", "-ar", "4000",
                "-f", "s16le", "pipe:1",
            ],
            check=False,
            capture_output=True,
            timeout=60,
        )
        raw = proc.stdout or b""
        if len(raw) >= 2:
            if len(raw) % 2 == 1:
                raw = raw[:-1]
            samples = array.array("h")
            samples.frombytes(raw)
            total_samples = len(samples)
            if total_samples > 0:
                chunk = max(1, total_samples // safe_bins)
                peaks_raw: list[float] = []
                for idx in range(safe_bins):
                    st = idx * chunk
                    if st >= total_samples:
                        peaks_raw.append(0.0)
                        continue
                    en = min(total_samples, st + chunk)
                    peak = 0
                    # Stride step keeps Python loop fast even for long videos
                    stride = max(1, (en - st) // 200)
                    for pos in range(st, en, stride):
                        val = abs(samples[pos])
                        peak = max(peak, val)
                    peaks_raw.append(float(peak))
                max_peak = max(peaks_raw) or 1.0
                peaks = [round(p / max_peak, 3) for p in peaks_raw]
            else:
                peaks = [0.0] * safe_bins
        else:
            peaks = [0.0] * safe_bins

        payload = {"peaks": peaks, "duration_sec": round(dur, 3), "has_audio": True}
        dest.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def extract_cover_frame(
        self,
        video_path: Path,
        output_jpg: Path,
        *,
        time_sec: float = 0.0,
    ) -> dict[str, Any]:
        """Extract a high-quality JPEG cover thumbnail at `time_sec`."""
        if not video_path.is_file():
            raise TimelineEditorError(f"Không tìm thấy video: {video_path}")
        info = self._probe_info(video_path)
        dur = max(0.1, float(info.get("duration_sec") or 0.1))
        safe_t = max(0.0, min(max(0.0, dur - 0.05), float(time_sec)))
        output_jpg.parent.mkdir(parents=True, exist_ok=True)
        tmp_jpg = output_jpg.with_name(f".{output_jpg.stem}.{uuid.uuid4().hex[:6]}.jpg")
        try:
            self._run_ffmpeg([
                "-ss", f"{safe_t:.3f}",
                "-i", str(video_path),
                "-frames:v", "1",
                "-q:v", "2",
                str(tmp_jpg),
            ], timeout=45)
            if not tmp_jpg.is_file() or tmp_jpg.stat().st_size == 0:
                raise TimelineEditorError("Không trích được ảnh bìa từ video.")
            os.replace(tmp_jpg, output_jpg)
        finally:
            tmp_jpg.unlink(missing_ok=True)
        return {
            "output_path": str(output_jpg),
            "filename": output_jpg.name,
            "time_sec": round(safe_t, 3),
            "size_bytes": output_jpg.stat().st_size,
        }


__all__ = [
    "TimelineEditor",
    "TimelineEditorError",
    "TimelineRenderCancelledError",
    "_safe_filename_stem",
    "compute_target_resolution",
    "validate_render_preflight",
]
