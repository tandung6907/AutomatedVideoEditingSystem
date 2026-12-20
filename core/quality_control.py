"""Quality Control Engine (Day 9): 8-point post-render verification, ASS sync check, and audio/frame diagnostics."""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings
from core.media_tools import resolve_ffmpeg_bin
from core.video_analyzer import VideoAnalyzer, _require_dep
from schemas.editing import EditingPlan
from schemas.profile import SubtitleRules
from schemas.quality import QualityCheckItem, QualityReport

logger = logging.getLogger(__name__)

_TARGET_RES: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}
_PREVIEW_RES: dict[str, tuple[int, int]] = {
    "9:16": (540, 960),
    "16:9": (960, 540),
    "1:1": (720, 720),
}


def _parse_ass_time(raw: str) -> float:
    """Parse ASS timestamp H:MM:SS.cc into seconds."""
    parts = raw.strip().split(":")
    if len(parts) != 3:
        return 0.0
    try:
        hours = int(parts[0])
        minutes = int(parts[1])
        sec = float(parts[2])
        return hours * 3600.0 + minutes * 60.0 + sec
    except ValueError:
        return 0.0


def _strip_ass_tags(text: str) -> str:
    cleaned = re.sub(r"\{[^}]*\}", "", text)
    return cleaned.replace(r"\N", "\n").replace(r"\n", "\n").strip()


def parse_ass_dialogues(ass_path: Path) -> tuple[bool, list[dict[str, Any]], list[str]]:
    """Parse an ASS file and return (has_required_sections, dialogues, structural_errors)."""
    content = ass_path.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []
    for section in ("[Script Info]", "[V4+ Styles]", "[Events]"):
        if section not in content:
            errors.append(f"Thiếu section {section} trong file ASS.")

    dialogues: list[dict[str, Any]] = []
    for line in content.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        payload = line[len("Dialogue:") :].strip()
        # ASS Dialogue has 9 comma-separated fields before Text
        parts = payload.split(",", 9)
        if len(parts) < 10:
            errors.append("Có dòng Dialogue ASS sai định dạng số cột.")
            continue
        start_sec = _parse_ass_time(parts[1])
        end_sec = _parse_ass_time(parts[2])
        plain_text = _strip_ass_tags(parts[9])
        dialogues.append(
            {
                "start_sec": start_sec,
                "end_sec": end_sec,
                "text": plain_text,
                "lines": [ln.strip() for ln in plain_text.splitlines() if ln.strip()],
            }
        )

    return len(errors) == 0, dialogues, errors


class QualityControlEngine:
    """Validates rendered video across 8 commercial QC checkpoints."""

    def __init__(
        self,
        settings: Settings | None = None,
        analyzer: VideoAnalyzer | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.analyzer = analyzer or VideoAnalyzer(settings=self.settings)

    def _probe_audio_levels(self, video_path: Path) -> tuple[float | None, float | None, float | None]:
        """Measure (max_volume_db, mean_volume_db, lufs) using FFmpeg volumedetect & ebur128."""
        ffmpeg_bin = resolve_ffmpeg_bin(self.settings)
        max_vol: float | None = None
        mean_vol: float | None = None
        lufs: float | None = None

        try:
            proc = subprocess.run(
                [ffmpeg_bin, "-i", str(video_path), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            stderr = proc.stderr or ""
            m_max = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", stderr)
            m_mean = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", stderr)
            if m_max:
                max_vol = float(m_max.group(1))
            if m_mean:
                mean_vol = float(m_mean.group(1))
        except Exception as exc:
            logger.debug("volumedetect failed: %s", exc)

        try:
            proc2 = subprocess.run(
                [ffmpeg_bin, "-i", str(video_path), "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc2.stderr or "")
            if matches:
                lufs = float(matches[-1])
        except Exception:
            pass

        return max_vol, mean_vol, lufs

    def inspect(
        self,
        rendered_video_path: Path,
        plan: EditingPlan | None = None,
        *,
        preview: bool = False,
        subtitle_ass_path: Path | None = None,
        expected_words: list[dict[str, Any]] | None = None,
        subtitle_rules: SubtitleRules | None = None,
        expected_duration_sec: float | None = None,
        input_duration_sec: float | None = None,
        require_subtitles: bool = False,
        expect_audio: bool | None = None,
    ) -> QualityReport:
        """Run full 8-point post-render QC inspection on `rendered_video_path`."""
        path = Path(rendered_video_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Rendered video not found: {path}")

        meta = self.analyzer.probe_metadata(path)
        checks: list[QualityCheckItem] = []
        warnings: list[str] = []
        suggestions: list[str] = []
        metrics: dict[str, Any] = {
            "width": meta.width,
            "height": meta.height,
            "fps": meta.fps,
            "duration_sec": meta.duration_sec,
            "has_audio": meta.has_audio,
        }

        # 1. Resolution check
        if plan is not None:
            res_map = _PREVIEW_RES if preview else _TARGET_RES
            exp_w, exp_h = res_map.get(plan.target_aspect_ratio, res_map["9:16"])
            res_ok = meta.width == exp_w and meta.height == exp_h
            res_detail = f"Thực tế {meta.width}x{meta.height} (kỳ vọng {exp_w}x{exp_h} cho {plan.target_aspect_ratio})."
            res_thresh = f"{exp_w}x{exp_h}"
        else:
            res_ok = meta.width >= 320 and meta.height >= 240
            res_detail = f"Độ phân giải {meta.width}x{meta.height}."
            res_thresh = ">=320x240"
        checks.append(
            QualityCheckItem(
                name="resolution",
                passed=res_ok,
                detail=res_detail,
                metric_value=f"{meta.width}x{meta.height}",
                threshold=res_thresh,
            )
        )
        if not res_ok:
            suggestions.append("Kiểm tra lại scale/crop trong render pipeline để khớp tỷ lệ khung hình mục tiêu.")

        # 2. FPS check
        fps_ok = 15.0 <= float(meta.fps) <= 120.0
        checks.append(
            QualityCheckItem(
                name="fps",
                passed=fps_ok,
                detail=f"Tốc độ khung hình {meta.fps:.2f} FPS.",
                metric_value=round(meta.fps, 2),
                threshold="15..120 FPS",
            )
        )
        if not fps_ok:
            suggestions.append("Chuẩn hóa FPS đầu ra về 24–60 FPS trước khi xuất.")

        # 3. Audio loudness & clipping check
        if not meta.has_audio:
            audio_ok = expect_audio is not True
            audio_detail = "Thiếu audio stream." if not audio_ok else "Video không có audio stream."
            if not audio_ok:
                suggestions.append("Kiểm tra lại mapping [outa] trong filter_complex của FFmpeg.")
            checks.append(
                QualityCheckItem(
                    name="audio_loudness_clipping",
                    passed=audio_ok,
                    detail=audio_detail,
                    metric_value="no_audio",
                    threshold="max_db < -0.1 & > -65.0",
                )
            )
        else:
            max_vol, mean_vol, lufs = self._probe_audio_levels(path)
            metrics["max_volume_db"] = max_vol
            metrics["mean_volume_db"] = mean_vol
            metrics["loudness_lufs"] = lufs
            if max_vol is None:
                audio_ok = False
                audio_detail = "Không đo được mức âm lượng audio đầu ra."
                suggestions.append("Kiểm tra codec audio AAC và luồng âm thanh đầu vào.")
            elif max_vol >= -0.1:
                audio_ok = False
                audio_detail = f"Phát hiện clipping âm thanh (max_volume={max_vol:.2f} dBFS >= -0.1 dBFS)."
                suggestions.append("Giảm bgm_base_volume_db thêm -3 dB và bật alimiter trong AudioEngine.")
            elif max_vol <= -65.0:
                audio_ok = False
                audio_detail = f"Âm thanh quá nhỏ / gần như câm (max_volume={max_vol:.2f} dBFS)."
                suggestions.append("Kiểm tra ngưỡng loudnorm hoặc tăng gain giọng nói.")
            else:
                audio_ok = True
                lufs_txt = f", {lufs:.1f} LUFS" if lufs is not None else ""
                audio_detail = f"Âm thanh sạch, không clipping (peak={max_vol:.2f} dBFS{lufs_txt})."
            checks.append(
                QualityCheckItem(
                    name="audio_loudness_clipping",
                    passed=audio_ok,
                    detail=audio_detail,
                    metric_value=max_vol,
                    threshold="-65.0 < peak_dBFS < -0.1",
                )
            )

        # 4. Subtitle presence & format check
        ass_candidate = Path(subtitle_ass_path) if subtitle_ass_path else None
        if ass_candidate is None and path.with_suffix(".ass").is_file():
            ass_candidate = path.with_suffix(".ass")

        parsed_dialogues: list[dict[str, Any]] = []
        if ass_candidate is not None:
            if not ass_candidate.is_file():
                sub_ok = False
                sub_detail = f"Không tìm thấy file phụ đề ASS: {ass_candidate.name}."
                suggestions.append("Kiểm tra bước sinh file .ass từ SubtitleEngine.")
            else:
                struct_ok, parsed_dialogues, struct_errs = parse_ass_dialogues(ass_candidate)
                max_words_rule = int(subtitle_rules.max_words_per_line) if subtitle_rules else 4
                max_lines_rule = int(subtitle_rules.max_lines) if subtitle_rules else 2
                max_chars_allowed = max(24, max_words_rule * 11)
                overflow_lines: list[str] = []
                too_many_lines = False
                for dlg in parsed_dialogues:
                    if len(dlg["lines"]) > max_lines_rule:
                        too_many_lines = True
                    for ln in dlg["lines"]:
                        if len(ln) > max_chars_allowed:
                            overflow_lines.append(ln)

                if not struct_ok:
                    sub_ok = False
                    sub_detail = "; ".join(struct_errs)
                    suggestions.append("Tạo lại file ASS đúng chuẩn v4.00+.")
                elif len(parsed_dialogues) == 0:
                    sub_ok = False
                    sub_detail = "File ASS không có dòng Dialogue nào."
                    suggestions.append("Đảm bảo ASR hoặc text_preview có dữ liệu trước khi gọi generate_ass().")
                elif overflow_lines or too_many_lines:
                    sub_ok = False
                    sub_detail = (
                        f"Phụ đề có nguy cơ tràn khung ({len(overflow_lines)} dòng > {max_chars_allowed} ký tự)."
                    )
                    suggestions.append("Giảm font_size 10% hoặc siết max_words_per_line trong EditingPlan.")
                else:
                    sub_ok = True
                    sub_detail = f"Phụ đề ASS hợp lệ ({len(parsed_dialogues)} cues, không tràn khung)."
        elif require_subtitles:
            sub_ok = False
            sub_detail = "Thiếu file phụ đề ASS bắt buộc cho kiểm tra QC."
            suggestions.append("Bật sinh phụ đề ASS trong pipeline render.")
        else:
            sub_ok = True
            sub_detail = "Không có file ASS riêng cần kiểm tra (passed)."

        metrics["subtitle_cues_count"] = len(parsed_dialogues)
        checks.append(
            QualityCheckItem(
                name="subtitle_presence_format",
                passed=sub_ok,
                detail=sub_detail,
                metric_value=len(parsed_dialogues),
                threshold="ASS v4.00+ & no overflow",
            )
        )

        # 5. Corrupted or black frames check (OpenCV lazy import with metadata fallback)
        decoded_frames = 0
        black_frames = 0
        frame_means: list[float] = []
        cv_available = True
        try:
            cv2 = _require_dep("cv2", "QualityControlEngine.inspect")
            np = _require_dep("numpy", "QualityControlEngine.inspect")
        except RuntimeError:
            cv_available = False

        if cv_available:
            cap = cv2.VideoCapture(str(path))
            try:
                if cap.isOpened():
                    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                    if total_frames > 0:
                        indices = sorted(
                            {int(i) for i in np.linspace(0, max(0, total_frames - 1), num=min(24, max(1, total_frames)))}
                        )
                        for idx_pos, frame_idx in enumerate(indices):
                            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                            ret, frame = cap.read()
                            if not ret or frame is None:
                                continue
                            decoded_frames += 1
                            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                            mean_v = float(np.mean(gray))
                            std_v = float(np.std(gray))
                            frame_means.append(mean_v)
                            # Ignore very first/last boundary frames for intentional fades
                            is_edge = len(indices) >= 5 and idx_pos in (0, len(indices) - 1)
                            if not is_edge and mean_v < 8.0 and std_v < 4.0:
                                black_frames += 1
                    else:
                        for _ in range(12):
                            ret, frame = cap.read()
                            if not ret or frame is None:
                                break
                            decoded_frames += 1
                            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                            mean_v = float(np.mean(gray))
                            std_v = float(np.std(gray))
                            frame_means.append(mean_v)
                            if mean_v < 8.0 and std_v < 4.0:
                                black_frames += 1
            finally:
                cap.release()

            black_ratio = (black_frames / decoded_frames) if decoded_frames > 0 else 1.0
            metrics["decoded_sample_frames"] = decoded_frames
            metrics["black_frame_ratio"] = round(black_ratio, 3)
            frames_ok = decoded_frames > 0 and black_ratio <= 0.30
            if decoded_frames == 0:
                frames_detail = "Không giải mã được frame hình nào (file video có thể bị hỏng)."
                suggestions.append("Render lại video nguồn vì luồng video bị lỗi decode.")
            elif black_ratio > 0.30:
                frames_detail = f"Phát hiện tỷ lệ khung hình đen bất thường ({black_ratio:.0%})."
                suggestions.append("Kiểm tra mốc trim hoặc filter brightness/eq gây tối khung hình.")
            else:
                frames_detail = f"Giải mã ổn định ({decoded_frames} frame mẫu, black_ratio={black_ratio:.0%})."
        else:
            black_ratio = 0.0
            metrics["decoded_sample_frames"] = 0
            metrics["black_frame_ratio"] = 0.0
            frames_ok = meta.width >= 64 and meta.height >= 64 and meta.duration_sec >= 0.2
            frames_detail = (
                "OpenCV không khả dụng — xác nhận luồng video hợp lệ qua metadata."
                if frames_ok
                else "Metadata video không hợp lệ (độ phân giải hoặc thời lượng quá nhỏ)."
            )
        checks.append(
            QualityCheckItem(
                name="corrupted_or_black_frames",
                passed=frames_ok,
                detail=frames_detail,
                metric_value=round(black_ratio, 3),
                threshold="decoded > 0 & black_ratio <= 0.30",
            )
        )

        # 6. Transition integrity & timeline duration consistency
        planned_dur = expected_duration_sec
        if planned_dur is None and plan is not None and plan.segments:
            planned_dur = sum(max(0.1, float(s.end_sec) - float(s.start_sec)) for s in plan.segments)
        if planned_dur is not None and planned_dur > 0:
            tol = max(1.8, planned_dur * 0.25)
            diff_dur = abs(meta.duration_sec - planned_dur)
            trans_ok = meta.duration_sec >= 0.2 and diff_dur <= tol
            trans_detail = f"Thời lượng đầu ra {meta.duration_sec:.2f}s (kỳ vọng ~{planned_dur:.2f}s, lệch {diff_dur:.2f}s)."
        else:
            trans_ok = meta.duration_sec >= 0.2
            trans_detail = f"Thời lượng đầu ra hợp lệ ({meta.duration_sec:.2f}s)."
        if not trans_ok:
            suggestions.append("Kiểm tra offset của xfade hoặc mốc trim/atrim để tránh cắt hụt chuyển cảnh.")
        checks.append(
            QualityCheckItem(
                name="transition_integrity",
                passed=trans_ok,
                detail=trans_detail,
                metric_value=round(meta.duration_sec, 3),
                threshold="within duration tolerance",
            )
        )

        # 7. Voice-subtitle sync check (<= 150ms)
        sync_words = expected_words or []
        if parsed_dialogues and sync_words:
            signed_drifts: list[float] = []
            word_cursor = 0
            for dlg in parsed_dialogues:
                if word_cursor >= len(sync_words):
                    break
                w_start = float(sync_words[word_cursor].get("start_sec", dlg["start_sec"]))
                signed_drifts.append(float(dlg["start_sec"]) - w_start)
                token_count = max(1, len(" ".join(dlg["lines"]).split()))
                word_cursor += token_count

            if signed_drifts:
                mean_signed = sum(signed_drifts) / len(signed_drifts)
                mean_abs_ms = (sum(abs(d) for d in signed_drifts) / len(signed_drifts)) * 1000.0
                metrics["sync_drift_sec"] = round(mean_signed, 4)
                metrics["sync_drift_ms"] = round(mean_abs_ms, 2)
                sync_ok = mean_abs_ms <= 150.0
                sync_detail = f"Độ lệch voice–subtitle trung bình: {mean_abs_ms:.1f} ms (ngưỡng <= 150 ms)."
                if not sync_ok:
                    suggestions.append("Căn chỉnh lại offset phụ đề trong SubtitleEngine theo word timestamps.")
            else:
                sync_ok = True
                sync_detail = "Không đủ mốc từ để đo độ lệch sync."
        else:
            sync_ok = True
            sync_detail = "Chưa có word timestamps/ASS đối chiếu (bỏ qua đo drift)."
        checks.append(
            QualityCheckItem(
                name="voice_subtitle_sync",
                passed=sync_ok,
                detail=sync_detail,
                metric_value=metrics.get("sync_drift_ms", 0.0),
                threshold="<= 150 ms",
            )
        )

        # 8. Content retention check
        if plan is not None and plan.segments:
            raw_sum = sum(max(0.1, float(s.end_sec) - float(s.start_sec)) for s in plan.segments)
            retention_ratio = meta.duration_sec / max(0.1, raw_sum)
            ret_ok = len(plan.segments) >= 1 and retention_ratio >= 0.15
            if input_duration_sec and input_duration_sec > 0:
                input_ret = meta.duration_sec / input_duration_sec
                metrics["input_retention_ratio"] = round(input_ret, 3)
                ret_ok = ret_ok and input_ret >= 0.08
            ret_detail = f"Giữ lại {len(plan.segments)} phân đoạn ({meta.duration_sec:.2f}s / {raw_sum:.2f}s kế hoạch)."
        else:
            ret_ok = meta.duration_sec >= 0.2
            ret_detail = f"Nội dung giữ lại hợp lệ ({meta.duration_sec:.2f}s)."
        if not ret_ok:
            suggestions.append("Kiểm tra EditingPlan để đảm bảo không cắt mất nội dung chính.")
        checks.append(
            QualityCheckItem(
                name="content_retention",
                passed=ret_ok,
                detail=ret_detail,
                metric_value=round(meta.duration_sec, 2),
                threshold=">= 15% of planned segments",
            )
        )

        passed_count = sum(1 for c in checks if c.passed)
        score = round((passed_count / len(checks)) * 100.0, 1)
        overall_passed = passed_count == len(checks)

        for c in checks:
            if not c.passed:
                warnings.append(f"[{c.name}] {c.detail}")

        return QualityReport(
            output_path=str(path),
            overall_passed=overall_passed,
            score=score,
            checks=checks,
            warnings=warnings,
            auto_fix_suggestions=list(dict.fromkeys(suggestions)),
            metrics=metrics,
        )
