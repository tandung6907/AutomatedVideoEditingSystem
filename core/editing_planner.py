"""Editing Planner (Day 5): Generates adaptive Pydantic EditingPlans via Claude API + heuristics."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Literal

from claude_integration.claude_client import ClaudeClient, ClaudeClientError
from config.settings import Settings, get_settings
from schemas.analysis import SilenceInterval, VideoAnalysisResult, WordTimestamp
from schemas.editing import EditingPlan, TimelineSegment
from schemas.profile import EditingProfile

logger = logging.getLogger(__name__)

EDITING_PLANNER_SYSTEM_PROMPT = """Bạn là Đạo diễn Dựng phim AI (Adaptive Editing Planner).
Dựa trên EditingProfile (quy tắc phong cách) và phân tích nội dung thực tế của video đầu vào (transcript, word timestamps, khoảng lặng, nhịp cảnh), hãy lập kế hoạch dựng `EditingPlan` tối ưu.

QUY TẮC THÍCH ỨNG BẮT BUỘC:
1. Hook–Main–Ending: Chọn câu/đoạn ấn tượng nhất (câu hỏi, con số, tuyên bố mạnh) làm `role="hook"` mở đầu (1.5s–4.5s), tiếp theo là `main` và `ending`.
2. Bảo vệ từ khóa: KHÔNG cắt giữa chừng một từ hoặc làm cụt từ khóa quan trọng; cắt khoảng lặng dài nhưng giữ padding ~80-120ms.
3. Không spam hiệu ứng: Đoạn nói chậm/cảm xúc (`speech_wps < 2.2`) giữ `zoom_scale = 1.0` và `transition_in = "hard_cut"`.
4. Trả về DUY NHẤT JSON object khớp schema `EditingPlan`.
"""

_HOOK_POWER_WORDS = {
    "bí quyết",
    "tại sao",
    "bất ngờ",
    "sự thật",
    "cách",
    "đừng",
    "ngay",
    "quan trọng",
    "top",
    "secret",
    "why",
    "how",
    "stop",
    "mistake",
    "best",
    "never",
    "always",
    "fact",
    "hack",
}

_STOP_WORDS = {
    "và",
    "của",
    "là",
    "có",
    "cho",
    "trong",
    "với",
    "một",
    "các",
    "những",
    "này",
    "đó",
    "thì",
    "mà",
    "để",
    "khi",
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "you",
    "are",
    "was",
}


def _coerce_analysis_dict(input_analysis: VideoAnalysisResult | dict[str, Any]) -> dict[str, Any]:
    if isinstance(input_analysis, VideoAnalysisResult):
        return input_analysis.model_dump(mode="json")
    return dict(input_analysis)


def _extract_words(audio_dict: dict[str, Any]) -> list[WordTimestamp]:
    raw_words = audio_dict.get("words") or []
    words: list[WordTimestamp] = []
    for item in raw_words:
        try:
            wt = WordTimestamp.model_validate(item)
            if wt.end_sec > wt.start_sec and wt.word.strip():
                words.append(wt)
        except Exception:
            continue
    words.sort(key=lambda w: (w.start_sec, w.end_sec))
    return words


def _extract_silences(audio_dict: dict[str, Any]) -> list[SilenceInterval]:
    raw_sil = audio_dict.get("silence_intervals") or []
    silences: list[SilenceInterval] = []
    for item in raw_sil:
        try:
            si = SilenceInterval.model_validate(item)
            if si.end_sec > si.start_sec:
                silences.append(si)
        except Exception:
            continue
    silences.sort(key=lambda s: (s.start_sec, s.end_sec))
    return silences


def _protect_word_boundaries(
    start_sec: float,
    end_sec: float,
    words: list[WordTimestamp],
    duration_sec: float,
) -> tuple[float, float]:
    """Shift cut boundaries outward if they split inside an active word timestamp."""
    new_s = start_sec
    new_e = end_sec
    for w in words:
        if w.start_sec < new_s < w.end_sec:
            new_s = min(new_s, max(0.0, w.start_sec - 0.03))
        if w.start_sec < new_e < w.end_sec:
            new_e = max(new_e, min(duration_sec, w.end_sec + 0.03))
    return round(max(0.0, new_s), 3), round(min(duration_sec, new_e), 3)


def _words_in_range(
    words: list[WordTimestamp], start_sec: float, end_sec: float
) -> list[WordTimestamp]:
    return [w for w in words if w.end_sec > start_sec + 0.02 and w.start_sec < end_sec - 0.02]


def _pick_highlight_words(seg_words: list[WordTimestamp], limit: int = 3) -> list[str]:
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()
    for w in seg_words:
        cleaned = re.sub(r"[^\w\u00C0-\u024F\u1E00-\u1EFF]", "", w.word.strip())
        lower = cleaned.lower()
        if len(cleaned) < 3 or lower in _STOP_WORDS or lower in seen:
            continue
        seen.add(lower)
        score = len(cleaned)
        if any(ch.isdigit() for ch in cleaned):
            score += 6
        if lower in _HOOK_POWER_WORDS:
            score += 5
        candidates.append((score, cleaned))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return [word for _, word in candidates[:limit]]


def _score_hook_candidate(text: str, duration_sec: float, wps: float, target_hook_sec: float) -> float:
    score = 0.0
    lower = text.lower()
    if "?" in text:
        score += 4.5
    if "!" in text:
        score += 2.0
    if any(ch.isdigit() for ch in text):
        score += 3.0
    for kw in _HOOK_POWER_WORDS:
        if kw in lower:
            score += 2.5
    # Prefer segments near target hook length (1.5s - 4.5s)
    if 1.4 <= duration_sec <= max(4.8, target_hook_sec + 1.5):
        score += 3.0 - abs(duration_sec - target_hook_sec) * 0.4
    if wps >= 2.2:
        score += 1.5
    return score


class EditingPlanner:
    """Creates content-aware EditingPlan objects guided by a saved EditingProfile."""

    def __init__(
        self,
        claude_client: ClaudeClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.claude_client = claude_client or ClaudeClient(settings=self.settings)

    def create_plan(
        self,
        job_id: str,
        input_video_path: Path,
        profile: EditingProfile,
        input_analysis: VideoAnalysisResult | dict[str, Any],
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16",
        *,
        user_preferences: list[dict[str, Any]] | None = None,
        use_claude: bool = True,
    ) -> EditingPlan:
        """Build a validated adaptive EditingPlan for an input video."""
        analysis = _coerce_analysis_dict(input_analysis)
        meta = analysis.get("metadata") or {}
        duration_sec = float(meta.get("duration_sec") or (analysis.get("audio") or {}).get("duration_sec") or 0.0)
        if duration_sec <= 0.0:
            raise ValueError("Video đầu vào có thời lượng <= 0 giây, không thể lập EditingPlan.")

        plan: EditingPlan | None = None
        if use_claude and self.claude_client.is_configured():
            try:
                plan = self._plan_with_claude(
                    job_id=job_id,
                    input_video_path=input_video_path,
                    profile=profile,
                    analysis=analysis,
                    target_aspect_ratio=target_aspect_ratio,
                    user_preferences=user_preferences or [],
                )
            except (ClaudeClientError, Exception) as exc:
                logger.warning("Claude EditingPlanner fallback to adaptive heuristic (%s).", exc)

        if plan is None:
            plan = self._build_heuristic_plan(
                job_id=job_id,
                input_video_path=input_video_path,
                profile=profile,
                analysis=analysis,
                target_aspect_ratio=target_aspect_ratio,
                user_preferences=user_preferences or [],
            )

        validated = self.validate_plan_timeline(
            plan=plan,
            source_duration_sec=duration_sec,
            words=_extract_words(analysis.get("audio") or {}),
        )
        logger.info(
            "EditingPlan ready job_id=%s mode=%s segments=%d est_dur=%.2fs removed_silence=%.2fs",
            validated.job_id,
            validated.planner_mode,
            len(validated.segments),
            validated.estimated_output_duration_sec,
            validated.removed_silence_sec,
        )
        return validated

    def _plan_with_claude(
        self,
        *,
        job_id: str,
        input_video_path: Path,
        profile: EditingProfile,
        analysis: dict[str, Any],
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"],
        user_preferences: list[dict[str, Any]],
    ) -> EditingPlan:
        audio = analysis.get("audio") or {}
        compact_context = {
            "job_id": job_id,
            "input_video_path": str(input_video_path),
            "target_aspect_ratio": target_aspect_ratio,
            "duration_sec": (analysis.get("metadata") or {}).get("duration_sec", 0.0),
            "profile_rules": profile.model_dump(mode="json"),
            "user_preferences": [p.get("rule_text") for p in user_preferences if p.get("rule_text")],
            "input_scenes": (analysis.get("editing") or {}).get("scenes", [])[:40],
            "silence_intervals": audio.get("silence_intervals", [])[:50],
            "transcript_segments": audio.get("transcript_segments", [])[:50],
        }
        user_prompt = (
            "Hãy lập EditingPlan JSON cho video sau theo đúng schema EditingPlan:\n"
            + json.dumps(compact_context, indent=2, ensure_ascii=False)
        )
        raw_plan = self.claude_client.request_structured_json(
            EDITING_PLANNER_SYSTEM_PROMPT,
            user_prompt,
            max_tokens=3500,
        )
        raw_plan["job_id"] = job_id
        raw_plan["input_video_path"] = str(input_video_path)
        raw_plan["profile_name"] = profile.profile_name
        raw_plan["target_aspect_ratio"] = target_aspect_ratio
        raw_plan["planner_mode"] = "claude_api"
        return EditingPlan.model_validate(raw_plan)

    def _build_heuristic_plan(
        self,
        *,
        job_id: str,
        input_video_path: Path,
        profile: EditingProfile,
        analysis: dict[str, Any],
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"],
        user_preferences: list[dict[str, Any]],
    ) -> EditingPlan:
        meta = analysis.get("metadata") or {}
        audio = analysis.get("audio") or {}
        duration_sec = float(meta.get("duration_sec") or audio.get("duration_sec") or 0.0)
        words = _extract_words(audio)
        silences = _extract_silences(audio)

        # 1. Subtract silences >= min_duration_ms while keeping natural padding (~80-120ms)
        min_sil_sec = max(0.15, profile.pacing.silence_min_duration_ms / 1000.0)
        pad_sec = max(0.08, min(0.14, profile.pacing.silence_padding_ms / 1000.0))

        kept_intervals: list[tuple[float, float]] = []
        if profile.pacing.remove_silence and silences:
            active_silences = [s for s in silences if s.duration_sec >= min_sil_sec]
            cursor = 0.0
            for sil in active_silences:
                seg_end = min(duration_sec, sil.start_sec + pad_sec)
                if seg_end - cursor >= 0.2:
                    kept_intervals.append((round(cursor, 3), round(seg_end, 3)))
                cursor = max(cursor, max(0.0, sil.end_sec - pad_sec))
            if duration_sec - cursor >= 0.2:
                kept_intervals.append((round(cursor, 3), round(duration_sec, 3)))
        if not kept_intervals:
            kept_intervals = [(0.0, round(duration_sec, 3))]

        # Merge intervals closer than 0.12s and protect word boundaries
        merged: list[tuple[float, float]] = []
        for s_t, e_t in kept_intervals:
            s_t, e_t = _protect_word_boundaries(s_t, e_t, words, duration_sec)
            if e_t - s_t < 0.18:
                continue
            if merged and s_t <= merged[-1][1] + 0.12:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e_t))
            else:
                merged.append((s_t, e_t))

        if not merged:
            merged = [(0.0, round(duration_sec, 3))]

        # 2. Subdivide overly long intervals to match profile pacing (respecting word gaps)
        max_shot = max(2.0, float(profile.pacing.max_shot_duration_sec or 4.5))
        target_shot = max(1.5, float(profile.pacing.avg_shot_duration_sec or 2.5))
        chunks: list[tuple[float, float]] = []

        for s_t, e_t in merged:
            span = e_t - s_t
            if span <= max_shot:
                chunks.append((s_t, e_t))
                continue

            cur = s_t
            while (e_t - cur) > max_shot:
                ideal_cut = cur + target_shot
                seg_words = _words_in_range(words, cur, e_t)
                cut_point = ideal_cut
                if seg_words:
                    # Pick gap between words nearest ideal_cut
                    best_gap_dist = 999.0
                    for w_idx in range(len(seg_words) - 1):
                        gap_mid = (seg_words[w_idx].end_sec + seg_words[w_idx + 1].start_sec) / 2.0
                        if cur + 0.8 <= gap_mid <= e_t - 0.8:
                            dist = abs(gap_mid - ideal_cut)
                            if dist < best_gap_dist:
                                best_gap_dist = dist
                                cut_point = gap_mid
                cut_point, _ = _protect_word_boundaries(cur, cut_point, words, duration_sec)
                if cut_point <= cur + 0.35 or (e_t - cut_point) < 0.35:
                    break
                chunks.append((round(cur, 3), round(cut_point, 3)))
                cur = round(cut_point, 3)
            if e_t - cur >= 0.18:
                chunks.append((round(cur, 3), round(e_t, 3)))

        # 3. Build candidate metadata (text preview, speech WPS, hook score)
        target_hook_sec = float((profile.structure or {}).get("hook_duration_sec") or 3.0)
        transcript_segs = audio.get("transcript_segments") or []

        candidates: list[dict[str, Any]] = []
        for s_t, e_t in chunks:
            seg_words = _words_in_range(words, s_t, e_t)
            if seg_words:
                text_preview = " ".join(w.word for w in seg_words).strip()
                word_count = len(seg_words)
            else:
                overlapping_ts = [
                    str(ts.get("text", "")).strip()
                    for ts in transcript_segs
                    if float(ts.get("end_sec", 0)) > s_t and float(ts.get("start_sec", 0)) < e_t
                ]
                text_preview = " ".join(t for t in overlapping_ts if t and not t.startswith("[speech_segment_")).strip()
                word_count = len(text_preview.split()) if text_preview else 0

            dur = max(0.1, e_t - s_t)
            wps = round(word_count / dur, 2) if word_count > 0 else 0.0
            hook_score = _score_hook_candidate(text_preview, dur, wps, target_hook_sec)
            candidates.append(
                {
                    "start_sec": s_t,
                    "end_sec": e_t,
                    "seg_words": seg_words,
                    "text_preview": text_preview,
                    "wps": wps,
                    "hook_score": hook_score,
                }
            )

        # 4. Select best Hook candidate and order Hook -> Main -> Ending
        ordered = list(candidates)
        if len(ordered) >= 2:
            best_idx = max(range(len(ordered)), key=lambda i: ordered[i]["hook_score"])
            if best_idx > 0 and ordered[best_idx]["hook_score"] > ordered[0]["hook_score"] + 0.5:
                hook_item = ordered.pop(best_idx)
                ordered.insert(0, hook_item)

        # Check if profile/transitions permit zoom_punch
        zoom_allowed = any(
            t.get("type") == "zoom_punch" for t in (profile.transition_rules.allowed_transitions or [])
        )
        zoom_range = (profile.transition_rules.camera_movement or {}).get("zoom_range", [1.0, 1.12])
        default_zoom = float(zoom_range[1]) if isinstance(zoom_range, list) and len(zoom_range) >= 2 else 1.12
        default_zoom = round(max(1.0, min(1.35, default_zoom)), 2)

        # Respect user preferences (e.g., disable zoom if preference requests static framing)
        pref_text = " ".join(str(p.get("rule_text", "")).lower() for p in user_preferences)
        if "no zoom" in pref_text or "không zoom" in pref_text:
            zoom_allowed = False

        segments: list[TimelineSegment] = []
        total_n = len(ordered)
        for idx, item in enumerate(ordered, start=1):
            if idx == 1:
                role: Literal["hook", "main", "broll", "ending"] = "hook"
            elif idx == total_n and total_n >= 3:
                role = "ending"
            else:
                role = "main"

            wps = float(item["wps"])
            slow_speech = 0.0 < wps < 2.2

            if slow_speech:
                zoom_scale = 1.0
                transition_in = "hard_cut"
                reason = f"Nhịp nói chậm ({wps} wps) -> giữ khung hình ổn định, không spam zoom."
            elif role == "hook":
                zoom_scale = default_zoom if zoom_allowed else 1.05
                transition_in = "zoom_punch" if zoom_allowed else "hard_cut"
                reason = "Hook mở đầu giàu điểm nhấn (câu hỏi/từ khóa mạnh) theo cấu trúc Hook-Main-Ending."
            elif role == "ending":
                zoom_scale = 1.0
                transition_in = "hard_cut"
                reason = "Phân đoạn kết thúc / CTA."
            else:
                apply_zoom = zoom_allowed and (idx % 2 == 1)
                zoom_scale = round(min(1.12, default_zoom), 2) if apply_zoom else 1.0
                transition_in = "zoom_punch" if apply_zoom else profile.transition_rules.primary_cut_style
                reason = "Mạch nội dung chính đã loại bỏ khoảng lặng thừa."

            highlights = _pick_highlight_words(item["seg_words"], limit=3)
            segments.append(
                TimelineSegment(
                    segment_id=idx,
                    role=role,
                    start_sec=item["start_sec"],
                    end_sec=item["end_sec"],
                    zoom_scale=zoom_scale,
                    transition_in=transition_in,
                    broll_query=None,
                    highlight_words=highlights,
                    text_preview=item["text_preview"][:160],
                    reason=reason,
                    speech_wps=wps,
                )
            )

        bgm_tags = profile.audio_rules.bgm_mood_tags or ["upbeat"]
        return EditingPlan(
            job_id=job_id,
            input_video_path=str(input_video_path),
            profile_name=profile.profile_name,
            target_aspect_ratio=target_aspect_ratio,
            segments=segments,
            bgm_mood=bgm_tags[0],
            notes=(
                f"Adaptive EditingPlan theo profile '{profile.profile_name}' "
                f"(padding {int(pad_sec * 1000)}ms, bảo vệ ranh giới từ)."
            ),
            planner_mode="heuristic_fallback",
        )

    def validate_plan_timeline(
        self,
        plan: EditingPlan,
        source_duration_sec: float,
        words: list[WordTimestamp] | None = None,
    ) -> EditingPlan:
        """Sanitize segment bounds, enforce adaptive rules, and prevent overlaps."""
        cleaned: list[TimelineSegment] = []
        used_ranges: list[tuple[float, float]] = []
        word_list = words or []

        for seg in plan.segments:
            s = round(max(0.0, min(source_duration_sec, float(seg.start_sec))), 3)
            e = round(max(0.0, min(source_duration_sec, float(seg.end_sec))), 3)
            if word_list:
                s, e = _protect_word_boundaries(s, e, word_list, source_duration_sec)
            if e - s < 0.15:
                continue

            # Resolve overlaps against already-kept source slices: trim minor boundary
            # overlaps (e.g. from word-boundary padding) instead of dropping the whole segment.
            for u_s, u_e in used_ranges:
                if e <= u_s + 0.01 or s >= u_e - 0.01:
                    continue
                if s >= u_s and e <= u_e:
                    s = e
                    break
                if s < u_e <= e and (u_e - s) <= max(0.35, (e - s) * 0.4):
                    s = round(u_e, 3)
                elif s <= u_s < e and (e - u_s) <= max(0.35, (e - s) * 0.4):
                    e = round(u_s, 3)
                else:
                    s = e
                    break
            if e - s < 0.15:
                continue
            used_ranges.append((s, e))

            # Enforce anti-spam rule on slow speech
            zoom = float(seg.zoom_scale)
            trans = seg.transition_in
            if 0.0 < seg.speech_wps < 2.2:
                zoom = 1.0
                trans = "hard_cut"

            cleaned.append(
                seg.model_copy(
                    update={
                        "segment_id": len(cleaned) + 1,
                        "start_sec": s,
                        "end_sec": e,
                        "zoom_scale": round(max(1.0, min(2.5, zoom)), 2),
                        "transition_in": trans,
                    }
                )
            )

        if not cleaned and source_duration_sec > 0.15:
            cleaned = [
                TimelineSegment(
                    segment_id=1,
                    role="hook",
                    start_sec=0.0,
                    end_sec=round(source_duration_sec, 3),
                    zoom_scale=1.0,
                    transition_in="hard_cut",
                    reason="Fallback full-clip segment.",
                )
            ]

        kept_dur = round(sum(seg.end_sec - seg.start_sec for seg in cleaned), 3)
        removed_sil = round(max(0.0, source_duration_sec - kept_dur), 3)
        hook_seg = next((seg.segment_id for seg in cleaned if seg.role == "hook"), None)
        role_counts = {
            r: sum(1 for seg in cleaned if seg.role == r)
            for r in ("hook", "main", "broll", "ending")
        }

        return plan.model_copy(
            update={
                "segments": cleaned,
                "estimated_output_duration_sec": kept_dur,
                "removed_silence_sec": removed_sil,
                "hook_segment_id": hook_seg,
                "structure_summary": {
                    "source_duration_sec": round(source_duration_sec, 3),
                    "kept_duration_sec": kept_dur,
                    "removed_silence_sec": removed_sil,
                    "segments_total": len(cleaned),
                    "roles": role_counts,
                },
            }
        )
