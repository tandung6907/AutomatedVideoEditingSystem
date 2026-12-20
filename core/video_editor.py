"""Automated Video Editing Engine (Days 5-7): Rough-cut & Full Multi-Layer FFmpeg Render Pipeline."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from config.settings import Settings, get_settings
from core.audio_engine import AudioEngine, AudioFilterPlan
from core.color_broll_engine import BrollFilterResult, ColorBrollEngine
from core.hardware_accel import EncoderSelection, detect_video_encoder
from core.media_tools import resolve_ffmpeg_bin
from core.subtitle_engine import SubtitleEngine
from core.transition_engine import TransitionEngine
from core.video_analyzer import VideoAnalyzer, _require_dep
from schemas.analysis import VideoAnalysisResult
from schemas.editing import EditingPlan
from schemas.profile import EditingProfile

if TYPE_CHECKING:
    import numpy as np

logger = logging.getLogger(__name__)

TARGET_RESOLUTIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}

PREVIEW_RESOLUTIONS: dict[str, tuple[int, int]] = {
    "9:16": (540, 960),
    "16:9": (960, 540),
    "1:1": (720, 720),
}


@dataclass
class RenderOverrides:
    """Safe Auto-Fix and toggle overrides applied during full-pipeline rendering."""

    font_scale: float = 1.0
    max_words_per_line: int | None = None
    bgm_gain_adjust_db: float = 0.0
    enable_limiter: bool = False
    subtitle_offset_sec: float = 0.0
    enable_subtitles: bool = True
    enable_audio_mix: bool = True
    enable_color_grading: bool = True
    enable_transitions: bool = True
    enable_broll: bool = True


@dataclass
class FullRenderArtifact:
    """Detailed output metadata produced by VideoEditor.render_full()."""

    output_path: Path
    subtitle_ass_path: Path | None = None
    encoder_used: str = "libx264"
    is_gpu: bool = False
    width: int = 1080
    height: int = 1920
    fps: float = 30.0
    expected_duration_sec: float = 0.0
    remapped_words: list[dict[str, Any]] = field(default_factory=list)
    broll_count: int = 0
    bgm_used: str | None = None
    filter_complex: str = ""


def _make_even(value: int, minimum: int = 2) -> int:
    val = max(minimum, int(value))
    return val if val % 2 == 0 else val - 1


def _compute_saliency_center(
    frames_bgr: list[np.ndarray], src_w: int, src_h: int
) -> tuple[float, float]:
    """Locate primary subject centroid using OpenCV 5.1-safe skin, edge, and motion saliency."""
    if not frames_bgr:
        return src_w / 2.0, src_h / 2.0

    cv2 = _require_dep("cv2", "_compute_saliency_center")
    np = _require_dep("numpy", "_compute_saliency_center")
    accum: np.ndarray | None = None
    prev_gray: np.ndarray | None = None

    for frame in frames_bgr:
        small = cv2.resize(
            frame,
            (160, max(2, int(round(160 * src_h / max(1, src_w))))),
            interpolation=cv2.INTER_AREA,
        )
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)

        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        edge_map = np.sqrt(gx * gx + gy * gy)
        if float(np.max(edge_map)) > 0:
            edge_map /= float(np.max(edge_map))

        ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
        skin_mask = (
            (ycrcb[:, :, 1] >= 133)
            & (ycrcb[:, :, 1] <= 178)
            & (ycrcb[:, :, 2] >= 77)
            & (ycrcb[:, :, 2] <= 130)
        ).astype(np.float32)

        if prev_gray is not None:
            motion_map = cv2.absdiff(gray, prev_gray)
            if float(np.max(motion_map)) > 0:
                motion_map /= float(np.max(motion_map))
        else:
            motion_map = np.zeros_like(gray)
        prev_gray = gray

        contrast_map = np.abs(gray - float(np.mean(gray)))
        if float(np.max(contrast_map)) > 0:
            contrast_map /= float(np.max(contrast_map))

        score = 0.40 * edge_map + 0.30 * skin_mask + 0.20 * motion_map + 0.10 * contrast_map
        accum = score if accum is None else (accum + score)

    assert accum is not None
    sh, sw = accum.shape[:2]

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    total_energy = float(np.sum(accum))
    if total_energy < 1e-3:
        return src_w / 2.0, src_h / 2.0

    thresh = float(np.percentile(accum, 70))
    focused = np.where(accum >= thresh, accum, 0.0)
    f_sum = float(np.sum(focused))
    weights = focused if f_sum > 1e-4 else accum
    w_sum = float(np.sum(weights))

    cx_norm = float(np.sum(xx * weights) / w_sum) / max(1.0, float(sw - 1))
    cy_norm = float(np.sum(yy * weights) / w_sum) / max(1.0, float(sh - 1))
    return cx_norm * src_w, cy_norm * src_h


class VideoEditor:
    """Executes an EditingPlan using OpenCV Smart Reframe and single/multi-layer FFmpeg pipelines."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.analyzer = VideoAnalyzer(settings=self.settings)
        self.subtitle_engine = SubtitleEngine()
        self.audio_engine = AudioEngine()
        self.transition_engine = TransitionEngine()
        self.color_broll_engine = ColorBrollEngine()

    def compute_smart_crop_box(
        self,
        video_path: Path,
        start_sec: float,
        end_sec: float,
        target_w: int,
        target_h: int,
        zoom_scale: float = 1.0,
        *,
        src_width: int | None = None,
        src_height: int | None = None,
    ) -> tuple[int, int, int, int]:
        """Compute subject-centered FFmpeg crop box (crop_w, crop_h, crop_x, crop_y).

        Falls back cleanly to geometric center crop when OpenCV/NumPy are unavailable
        or frames cannot be decoded.
        """
        frames: list[Any] = []
        try:
            cv2 = _require_dep("cv2", "compute_smart_crop_box")
            np = _require_dep("numpy", "compute_smart_crop_box")
            cap = cv2.VideoCapture(str(video_path))
            try:
                if cap.isOpened():
                    if src_width is None or src_height is None:
                        src_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or target_w)
                        src_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or target_h)

                    sample_times = np.linspace(
                        max(0.0, start_sec),
                        max(start_sec + 0.05, end_sec - 0.05),
                        num=4,
                    )
                    for t_sec in sample_times:
                        cap.set(cv2.CAP_PROP_POS_MSEC, float(t_sec) * 1000.0)
                        ret, frame = cap.read()
                        if ret and frame is not None:
                            frames.append(frame)
            finally:
                cap.release()
        except Exception as exc:
            logger.debug("Smart crop saliency unavailable (%s); using center crop fallback.", exc)

        w = int(src_width or target_w)
        h = int(src_height or target_h)
        cx, cy = _compute_saliency_center(frames, w, h) if frames else (w / 2.0, h / 2.0)

        target_ratio = float(target_w) / float(max(1, target_h))
        src_ratio = float(w) / float(max(1, h))

        if src_ratio > target_ratio:
            base_h = h
            base_w = int(round(h * target_ratio))
        else:
            base_w = w
            base_h = int(round(w / target_ratio))

        scale = max(1.0, min(2.5, float(zoom_scale)))
        crop_w = _make_even(min(w, int(round(base_w / scale))))
        crop_h = _make_even(min(h, int(round(base_h / scale))))

        crop_x = int(round(cx - crop_w / 2.0))
        crop_y = int(round(cy - crop_h / 2.0))
        crop_x = max(0, min(w - crop_w, crop_x))
        crop_y = max(0, min(h - crop_h, crop_y))
        return crop_w, crop_h, crop_x, crop_y

    def render_rough_cut(
        self,
        plan: EditingPlan,
        profile: EditingProfile,
        output_path: Path,
        *,
        preview: bool = False,
    ) -> Path:
        """Render rough-cut video: Hook-Main-Ending cuts, silence removal, zoom & multi-ratio reframe."""
        input_path = Path(plan.input_video_path)
        if not input_path.exists() or not input_path.is_file():
            raise FileNotFoundError(f"Input video not found for render: {input_path}")
        if not plan.segments:
            raise ValueError("EditingPlan không có segment nào để render.")

        res_map = PREVIEW_RESOLUTIONS if preview else TARGET_RESOLUTIONS
        target_w, target_h = res_map.get(plan.target_aspect_ratio, res_map["9:16"])

        meta = self.analyzer.probe_metadata(input_path)
        src_w, src_h = meta.width, meta.height
        has_audio = meta.has_audio

        filter_parts: list[str] = []
        concat_inputs: list[str] = []

        src_dur = float(meta.duration_sec or 0.0)
        for idx, seg in enumerate(plan.segments):
            s_t = max(0.0, float(seg.start_sec))
            e_t = max(s_t + 0.1, float(seg.end_sec))
            if src_dur > 0.2:
                s_t = min(s_t, max(0.0, src_dur - 0.1))
                e_t = min(e_t, src_dur)
                if e_t <= s_t:
                    e_t = min(src_dur, s_t + 0.1)
            dur = max(0.05, e_t - s_t)

            cw, ch, cx, cy = self.compute_smart_crop_box(
                input_path,
                s_t,
                e_t,
                target_w,
                target_h,
                zoom_scale=seg.zoom_scale,
                src_width=src_w,
                src_height=src_h,
            )

            v_label = f"[v{idx}]"
            filter_parts.append(
                f"[0:v]trim=start={s_t:.3f}:end={e_t:.3f},setpts=PTS-STARTPTS,"
                f"crop={cw}:{ch}:{cx}:{cy},scale={target_w}:{target_h}:flags=lanczos,setsar=1{v_label}"
            )
            concat_inputs.append(v_label)

            if has_audio:
                a_label = f"[a{idx}]"
                fade_d = min(0.015, max(0.004, dur * 0.15))
                fade_out_st = max(0.0, dur - fade_d)
                filter_parts.append(
                    f"[0:a]atrim=start={s_t:.3f}:end={e_t:.3f},asetpts=PTS-STARTPTS,"
                    f"afade=t=in:st=0:d={fade_d:.3f},afade=t=out:st={fade_out_st:.3f}:d={fade_d:.3f}{a_label}"
                )
                concat_inputs.append(a_label)

        n_segs = len(plan.segments)
        if has_audio:
            filter_parts.append(
                f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=1[outv][outa]"
            )
        else:
            filter_parts.append(
                f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=0[outv]"
            )

        filter_complex = ";".join(filter_parts)

        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dest = dest.with_name(f".{dest.stem}.tmp{dest.suffix or '.mp4'}")

        ffmpeg_bin = resolve_ffmpeg_bin(self.settings)
        encoder = detect_video_encoder(ffmpeg_bin, self.settings.use_gpu, preview=preview)
        self._run_ffmpeg_encode(
            ffmpeg_bin=ffmpeg_bin,
            input_args=["-i", str(input_path)],
            filter_complex=filter_complex,
            has_audio=has_audio,
            encoder=encoder,
            tmp_dest=tmp_dest,
            dest=dest,
            preview=preview,
        )
        logger.info("Rough-cut render complete: %s (%d bytes)", dest, dest.stat().st_size)
        return dest

    def _exec_ffmpeg(
        self,
        cmd: list[str],
        *,
        expected_duration_sec: float = 0.0,
        progress_callback: Any | None = None,
        timeout: int = 600,
    ) -> tuple[int, str]:
        if progress_callback is None or expected_duration_sec <= 0.0:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            return proc.returncode, proc.stderr or ""

        prog_cmd = [cmd[0], "-nostats", "-progress", "pipe:1", *cmd[1:]]
        proc = subprocess.Popen(
            prog_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        last_pct = -1
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                key, _, val = line.strip().partition("=")
                if key in ("out_time_us", "out_time_ms"):
                    try:
                        out_sec = float(val) / 1_000_000.0
                        pct = min(99, max(0, int((out_sec / expected_duration_sec) * 100)))
                        if pct != last_pct:
                            last_pct = pct
                            progress_callback(pct)
                    except ValueError:
                        pass
                elif key == "progress" and val == "end" and last_pct < 100:
                    last_pct = 100
                    progress_callback(100)
            _, stderr = proc.communicate(timeout=timeout)
            return int(proc.returncode or 0), stderr or ""
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise

    def _run_ffmpeg_encode(
        self,
        *,
        ffmpeg_bin: str,
        input_args: list[str],
        filter_complex: str,
        has_audio: bool,
        encoder: EncoderSelection,
        tmp_dest: Path,
        dest: Path,
        preview: bool,
        expected_duration_sec: float = 0.0,
        progress_callback: Any | None = None,
    ) -> EncoderSelection:
        filter_script_path: Path | None = None
        if len(filter_complex) > 12000:
            fd, script_name = tempfile.mkstemp(prefix="vaie_fc_", suffix=".txt")
            os.close(fd)
            filter_script_path = Path(script_name)
            filter_script_path.write_text(filter_complex, encoding="utf-8")

        def _build_cmd(enc: EncoderSelection) -> list[str]:
            fc_args = (
                ["-filter_complex_script", str(filter_script_path)]
                if filter_script_path is not None
                else ["-filter_complex", filter_complex]
            )
            cmd = [ffmpeg_bin, "-y", *input_args, *fc_args, "-map", "[outv]"]
            if has_audio:
                cmd.extend(["-map", "[outa]", "-c:a", "aac", "-b:a", "128k"])
            else:
                cmd.append("-an")
            cmd.extend(["-c:v", enc.codec, *enc.extra_args, "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp_dest)])
            return cmd

        active_encoder = encoder
        try:
            rc, stderr_text = self._exec_ffmpeg(
                _build_cmd(active_encoder),
                expected_duration_sec=expected_duration_sec,
                progress_callback=progress_callback,
            )
            if rc != 0 and active_encoder.is_gpu:
                logger.warning("GPU encoder '%s' failed; retrying with CPU libx264.", active_encoder.codec)
                if tmp_dest.exists():
                    tmp_dest.unlink(missing_ok=True)
                active_encoder = detect_video_encoder(ffmpeg_bin, "cpu", preview=preview)
                rc, stderr_text = self._exec_ffmpeg(
                    _build_cmd(active_encoder),
                    expected_duration_sec=expected_duration_sec,
                    progress_callback=progress_callback,
                )

            if rc != 0:
                stderr_tail = "\n".join(stderr_text.splitlines()[-25:])
                raise RuntimeError(f"FFmpeg render failed (code {rc}): {stderr_tail}")

            os.replace(tmp_dest, dest)
            return active_encoder
        except Exception:
            if tmp_dest.exists():
                tmp_dest.unlink(missing_ok=True)
            raise
        finally:
            if filter_script_path is not None:
                filter_script_path.unlink(missing_ok=True)

    @staticmethod
    def _extract_raw_words(analysis: VideoAnalysisResult | dict[str, Any] | None) -> list[dict[str, Any]]:
        if analysis is None:
            return []
        if isinstance(analysis, VideoAnalysisResult):
            return [w.model_dump(mode="json") for w in analysis.audio.words]
        audio = analysis.get("audio")
        if isinstance(audio, dict):
            raw = audio.get("words")
            return list(raw) if isinstance(raw, list) else []
        return []

    def render_full(
        self,
        plan: EditingPlan,
        profile: EditingProfile,
        output_path: Path,
        *,
        analysis: VideoAnalysisResult | dict[str, Any] | None = None,
        preview: bool = False,
        overrides: RenderOverrides | None = None,
        bgm_path: Path | None = None,
        keep_subtitle_file: bool = False,
        progress_callback: Any | None = None,
    ) -> FullRenderArtifact:
        """Execute full single-pass FFmpeg render (cuts + reframe + transitions + color + B-roll + ASS + ducked audio)."""
        input_path = Path(plan.input_video_path)
        if not input_path.exists() or not input_path.is_file():
            raise FileNotFoundError(f"Input video not found for render: {input_path}")
        if not plan.segments:
            raise ValueError("EditingPlan không có segment nào để render.")

        opts = overrides or RenderOverrides()
        res_map = PREVIEW_RESOLUTIONS if preview else TARGET_RESOLUTIONS
        target_w, target_h = res_map.get(plan.target_aspect_ratio, res_map["9:16"])

        meta = self.analyzer.probe_metadata(input_path)
        src_w, src_h = meta.width, meta.height
        has_audio = meta.has_audio
        target_fps = float(meta.fps) if 15.0 <= float(meta.fps) <= 60.0 else 30.0

        filter_parts: list[str] = []
        v_seg_labels: list[str] = []
        a_seg_labels: list[str] = []
        durations_sec: list[float] = []
        requested_transitions: list[str] = []
        speech_wps_list: list[float] = []

        src_dur = float(meta.duration_sec or 0.0)
        for idx, seg in enumerate(plan.segments):
            s_t = max(0.0, float(seg.start_sec))
            e_t = max(s_t + 0.15, float(seg.end_sec))
            if src_dur > 0.2:
                s_t = min(s_t, max(0.0, src_dur - 0.15))
                e_t = min(e_t, src_dur)
                if e_t <= s_t:
                    e_t = min(src_dur, s_t + 0.15)
            dur = max(0.05, e_t - s_t)
            durations_sec.append(dur)
            requested_transitions.append(seg.transition_in if opts.enable_transitions else "hard_cut")
            speech_wps_list.append(float(seg.speech_wps or 0.0))

            cw, ch, cx, cy = self.compute_smart_crop_box(
                input_path,
                s_t,
                e_t,
                target_w,
                target_h,
                zoom_scale=seg.zoom_scale,
                src_width=src_w,
                src_height=src_h,
            )

            v_lbl = f"[vseg_{idx}]"
            filter_parts.append(
                f"[0:v]trim=start={s_t:.3f}:end={e_t:.3f},setpts=PTS-STARTPTS,"
                f"crop={cw}:{ch}:{cx}:{cy},scale={target_w}:{target_h}:flags=lanczos,"
                f"fps={target_fps:.2f},format=yuv420p,setsar=1,settb=AVTB{v_lbl}"
            )
            v_seg_labels.append(v_lbl)

            if has_audio:
                a_lbl = f"[aseg_{idx}]"
                fade_d = min(0.015, max(0.004, dur * 0.15))
                fade_out_st = max(0.0, dur - fade_d)
                filter_parts.append(
                    f"[0:a]atrim=start={s_t:.3f}:end={e_t:.3f},asetpts=PTS-STARTPTS,"
                    f"afade=t=in:st=0:d={fade_d:.3f},afade=t=out:st={fade_out_st:.3f}:d={fade_d:.3f}{a_lbl}"
                )
                a_seg_labels.append(a_lbl)

        # 1) Transitions (hard_cut / xfade + acrossfade)
        trans_res = self.transition_engine.build_chain(
            video_labels=v_seg_labels,
            audio_labels=a_seg_labels if has_audio else None,
            durations_sec=durations_sec,
            transition_types=requested_transitions,
            rules=profile.transition_rules,
            speech_wps_list=speech_wps_list,
            video_out_label="[v_trans]",
            audio_out_label="[a_trans]",
        )
        filter_parts.extend(trans_res.filter_parts)

        # 2) Color grading
        if opts.enable_color_grading:
            color_expr = self.color_broll_engine.build_color_filter(
                profile.color_grading, assets_dir=self.settings.assets_dir
            )
            filter_parts.append(f"{trans_res.video_output_label}{color_expr}[v_color]")
        else:
            filter_parts.append(f"{trans_res.video_output_label}null[v_color]")

        # 3) B-roll placements on output timeline
        broll_placements: list[dict[str, Any]] = []
        if opts.enable_broll and profile.broll_rules.get("enabled", True):
            max_ratio = float(profile.broll_rules.get("max_coverage_ratio", 0.35))
            max_broll_total = max(0.5, trans_res.total_duration_sec * max_ratio)
            accum_broll = 0.0
            cursor_out = 0.0
            for idx, seg in enumerate(plan.segments):
                if idx > 0 and (idx - 1) < len(trans_res.overlaps_sec):
                    cursor_out = max(0.0, cursor_out - trans_res.overlaps_sec[idx - 1])
                seg_dur = durations_sec[idx]
                query = (seg.broll_query or "").strip()
                if query or seg.role == "broll":
                    clip = self.color_broll_engine.resolve_broll_clip(
                        query or seg.text_preview or "broll", self.settings.assets_dir
                    )
                    if clip is not None and accum_broll < max_broll_total:
                        overlay_dur = min(seg_dur * 0.8, max_broll_total - accum_broll, 3.0)
                        if overlay_dur >= 0.4:
                            broll_placements.append(
                                {
                                    "path": clip,
                                    "start_sec": cursor_out + 0.1,
                                    "duration_sec": overlay_dur,
                                    "query": query,
                                }
                            )
                            accum_broll += overlay_dur
                cursor_out += seg_dur

        broll_res: BrollFilterResult = self.color_broll_engine.build_broll_overlays(
            "[v_color]",
            broll_placements,
            target_w=target_w,
            target_h=target_h,
            fps=target_fps,
            start_input_idx=1,
            output_label="[v_broll]",
        )
        filter_parts.extend(broll_res.filter_parts)

        # 4) Subtitles (.ass burn-in)
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir = Path(tempfile.mkdtemp(prefix="vaie_render_"))
        ass_output_path: Path | None = None
        remapped_words: list[dict[str, Any]] = []

        try:
            raw_words = self._extract_raw_words(analysis)
            remapped_words = self.subtitle_engine.remap_words_to_plan(
                raw_words,
                plan,
                transition_overlaps=trans_res.overlaps_sec,
                offset_sec=opts.subtitle_offset_sec,
            )
            all_keywords: list[str] = []
            for seg in plan.segments:
                all_keywords.extend(seg.highlight_words)

            if opts.enable_subtitles and remapped_words:
                ass_target = dest.with_suffix(".ass") if keep_subtitle_file else (tmp_dir / f"{plan.job_id}.ass")
                ass_output_path = self.subtitle_engine.generate_ass(
                    remapped_words,
                    profile.subtitle_rules,
                    ass_target,
                    highlight_keywords=all_keywords,
                    target_width=target_w,
                    target_height=target_h,
                    font_scale=opts.font_scale,
                    max_words_override=opts.max_words_per_line,
                )
                sub_filter = self.subtitle_engine.build_ffmpeg_subtitle_filter(
                    ass_output_path, fonts_dir=self.settings.assets_dir / "fonts"
                )
                filter_parts.append(f"{broll_res.output_label}{sub_filter}[outv]")
            else:
                filter_parts.append(f"{broll_res.output_label}null[outv]")

            # 5) Audio mixing, BGM ducking, SFX & Limiter
            audio_plan = AudioFilterPlan()
            audio_start_idx = 1 + len(broll_res.extra_inputs)
            mapped_audio = False
            if has_audio and trans_res.audio_output_label:
                if opts.enable_audio_mix:
                    resolved_bgm = self.audio_engine.resolve_bgm_file(
                        profile.audio_rules, self.settings.assets_dir, explicit_bgm=bgm_path
                    )
                    sfx_events: list[tuple[float, Path, float]] = []
                    if any(seg.role == "hook" for seg in plan.segments):
                        hook_sfx = self.audio_engine.resolve_sfx_file(
                            "on_hook_start", profile.audio_rules, self.settings.assets_dir
                        )
                        if hook_sfx is not None:
                            sfx_events.append((0.05, hook_sfx, -10.0))

                    audio_plan = self.audio_engine.build_audio_graph(
                        profile.audio_rules,
                        voice_label=trans_res.audio_output_label,
                        total_duration_sec=trans_res.total_duration_sec,
                        bgm_path=resolved_bgm,
                        sfx_events=sfx_events,
                        start_input_idx=audio_start_idx,
                        bgm_gain_adjust_db=opts.bgm_gain_adjust_db,
                        enable_limiter=opts.enable_limiter,
                        output_label="[outa]",
                    )
                    if (audio_plan.filter_complex or "").strip():
                        filter_parts.append(audio_plan.filter_complex)
                    else:
                        filter_parts.append(f"{trans_res.audio_output_label}anull[outa]")
                else:
                    filter_parts.append(f"{trans_res.audio_output_label}anull[outa]")
                mapped_audio = True

            filter_complex = ";".join(filter_parts)

            input_args: list[str] = ["-i", str(input_path)]
            for br_path in broll_res.extra_inputs:
                input_args.extend(["-stream_loop", "-1", "-i", str(br_path)])
            for a_path in audio_plan.extra_inputs:
                input_args.extend(["-i", str(a_path)])

            ffmpeg_bin = resolve_ffmpeg_bin(self.settings)
            encoder = detect_video_encoder(ffmpeg_bin, self.settings.use_gpu, preview=preview)
            tmp_dest = dest.with_name(f".{dest.stem}.tmp{dest.suffix or '.mp4'}")

            logger.info(
                "Full render job_id=%s (%s %dx%d, segments=%d, broll=%d, bgm=%s, encoder=%s, preview=%s)",
                plan.job_id,
                plan.target_aspect_ratio,
                target_w,
                target_h,
                len(plan.segments),
                len(broll_res.applied_brolls),
                audio_plan.bgm_used.name if audio_plan.bgm_used else "none",
                encoder.codec,
                preview,
            )

            used_encoder = self._run_ffmpeg_encode(
                ffmpeg_bin=ffmpeg_bin,
                input_args=input_args,
                filter_complex=filter_complex,
                has_audio=mapped_audio,
                encoder=encoder,
                tmp_dest=tmp_dest,
                dest=dest,
                preview=preview,
                expected_duration_sec=trans_res.total_duration_sec,
                progress_callback=progress_callback,
            )

            return FullRenderArtifact(
                output_path=dest,
                subtitle_ass_path=ass_output_path,
                encoder_used=used_encoder.codec,
                is_gpu=used_encoder.is_gpu,
                width=target_w,
                height=target_h,
                fps=round(target_fps, 2),
                expected_duration_sec=trans_res.total_duration_sec,
                remapped_words=remapped_words,
                broll_count=len(broll_res.applied_brolls),
                bgm_used=str(audio_plan.bgm_used) if audio_plan.bgm_used else None,
                filter_complex=filter_complex,
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def render(
        self,
        plan: EditingPlan,
        profile: EditingProfile,
        output_path: Path,
        preview: bool = False,
        *,
        full_pipeline: bool = False,
        analysis: VideoAnalysisResult | dict[str, Any] | None = None,
        overrides: RenderOverrides | None = None,
    ) -> Path:
        """Render video from EditingPlan (rough-cut by default, or full multi-layer pipeline)."""
        if full_pipeline:
            artifact = self.render_full(
                plan=plan,
                profile=profile,
                output_path=output_path,
                analysis=analysis,
                preview=preview,
                overrides=overrides,
            )
            return artifact.output_path
        return self.render_rough_cut(plan=plan, profile=profile, output_path=output_path, preview=preview)
