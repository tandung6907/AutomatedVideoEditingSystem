"""Automated Video Editing Engine (Day 5): Rough-cut concatenation, Smart Reframe & Multi-Ratio."""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from config.settings import Settings, get_settings
from core.media_tools import resolve_ffmpeg_bin
from schemas.editing import EditingPlan
from schemas.profile import EditingProfile
from core.video_analyzer import VideoAnalyzer, _require_dep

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
        small = cv2.resize(frame, (160, max(2, int(round(160 * src_h / max(1, src_w))))), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)

        # Edge energy
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        edge_map = np.sqrt(gx * gx + gy * gy)
        if float(np.max(edge_map)) > 0:
            edge_map /= float(np.max(edge_map))

        # YCrCb skin-tone likelihood
        ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
        skin_mask = (
            (ycrcb[:, :, 1] >= 133)
            & (ycrcb[:, :, 1] <= 178)
            & (ycrcb[:, :, 2] >= 77)
            & (ycrcb[:, :, 2] <= 130)
        ).astype(np.float32)

        # Inter-frame motion energy
        if prev_gray is not None:
            motion_map = cv2.absdiff(gray, prev_gray)
            if float(np.max(motion_map)) > 0:
                motion_map /= float(np.max(motion_map))
        else:
            motion_map = np.zeros_like(gray)
        prev_gray = gray

        # Brightness contrast from mean background (highlights bright subjects on dark bg or vice versa)
        contrast_map = np.abs(gray - float(np.mean(gray)))
        if float(np.max(contrast_map)) > 0:
            contrast_map /= float(np.max(contrast_map))

        score = 0.40 * edge_map + 0.30 * skin_mask + 0.20 * motion_map + 0.10 * contrast_map
        accum = score if accum is None else (accum + score)

    assert accum is not None
    sh, sw = accum.shape[:2]

    # Add a gentle center bias only as tie-breaker when image is completely flat
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    total_energy = float(np.sum(accum))
    if total_energy < 1e-3:
        return src_w / 2.0, src_h / 2.0

    # Emphasize high-saliency pixels (above 65th percentile) to avoid flat background pulling centroid to center
    thresh = float(np.percentile(accum, 70))
    focused = np.where(accum >= thresh, accum, 0.0)
    f_sum = float(np.sum(focused))
    weights = focused if f_sum > 1e-4 else accum
    w_sum = float(np.sum(weights))

    cx_norm = float(np.sum(xx * weights) / w_sum) / max(1.0, float(sw - 1))
    cy_norm = float(np.sum(yy * weights) / w_sum) / max(1.0, float(sh - 1))
    return cx_norm * src_w, cy_norm * src_h


class VideoEditor:
    """Executes an EditingPlan using OpenCV Smart Reframe and FFmpeg render pipeline."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.analyzer = VideoAnalyzer(settings=self.settings)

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
        """Compute subject-centered FFmpeg crop box (crop_w, crop_h, crop_x, crop_y)."""
        cv2 = _require_dep("cv2", "compute_smart_crop_box")
        np = _require_dep("numpy", "compute_smart_crop_box")
        frames: list[np.ndarray] = []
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

        w = int(src_width or target_w)
        h = int(src_height or target_h)
        cx, cy = _compute_saliency_center(frames, w, h)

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

        for idx, seg in enumerate(plan.segments):
            s_t = max(0.0, float(seg.start_sec))
            e_t = max(s_t + 0.1, float(seg.end_sec))
            dur = e_t - s_t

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
        preset = "ultrafast" if preview else "veryfast"
        crf = "26" if preview else "22"

        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(input_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[outv]",
        ]
        if has_audio:
            cmd.extend(["-map", "[outa]", "-c:a", "aac", "-b:a", "128k"])
        else:
            cmd.append("-an")

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                preset,
                "-crf",
                crf,
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(tmp_dest),
            ]
        )

        logger.info(
            "Rendering rough-cut job_id=%s (%s %dx%d, segments=%d, preview=%s)",
            plan.job_id,
            plan.target_aspect_ratio,
            target_w,
            target_h,
            n_segs,
            preview,
        )
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode != 0:
                stderr_tail = "\n".join((proc.stderr or "").splitlines()[-20:])
                raise RuntimeError(f"FFmpeg render failed (code {proc.returncode}): {stderr_tail}")
            os.replace(tmp_dest, dest)
        except Exception:
            if tmp_dest.exists():
                tmp_dest.unlink(missing_ok=True)
            raise

        logger.info("Rough-cut render complete: %s (%d bytes)", dest, dest.stat().st_size)
        return dest

    def render(
        self,
        plan: EditingPlan,
        profile: EditingProfile,
        output_path: Path,
        preview: bool = False,
    ) -> Path:
        """Render video from EditingPlan (Day 5 rough-cut + multi-ratio reframe)."""
        return self.render_rough_cut(plan=plan, profile=profile, output_path=output_path, preview=preview)
