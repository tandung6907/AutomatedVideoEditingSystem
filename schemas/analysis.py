"""Pydantic schemas for the Video Analysis Engine (Visual, Editing, Audio, Subtitle)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class VideoTechnicalMetadata(BaseModel):
    """Technical metadata probed via FFprobe or PyAV."""

    width: int = Field(ge=0)
    height: int = Field(ge=0)
    fps: float = Field(ge=0.0)
    duration_sec: float = Field(ge=0.0)
    video_codec: str = "unknown"
    pixel_format: str = "unknown"
    bitrate_bps: int = Field(default=0, ge=0)
    audio_codec: str | None = None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None
    has_audio: bool = False
    has_embedded_subtitles: bool = False
    embedded_subtitle_streams: list[dict[str, Any]] = Field(default_factory=list)
    aspect_ratio: str = "16:9"
    file_size_bytes: int = Field(default=0, ge=0)
    probe_backend: Literal["ffprobe", "pyav"] = "pyav"


class SceneCutInfo(BaseModel):
    """Single detected scene boundary interval."""

    index: int
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    duration_sec: float = Field(ge=0.0)


class EditingMetrics(BaseModel):
    """Shot pacing and cut metrics from PySceneDetect."""

    total_scenes: int = Field(default=0, ge=0)
    scenes: list[SceneCutInfo] = Field(default_factory=list)
    avg_shot_duration_sec: float = Field(default=0.0, ge=0.0)
    min_shot_duration_sec: float = Field(default=0.0, ge=0.0)
    max_shot_duration_sec: float = Field(default=0.0, ge=0.0)
    cuts_per_minute: float = Field(default=0.0, ge=0.0)
    detected_pacing_label: Literal["fast", "medium", "slow"] = "medium"


class VisualAnalysisMetrics(BaseModel):
    """Visual color, lighting, and optical flow camera/zoom metrics."""

    avg_brightness: float = 0.0
    std_brightness: float = 0.0
    avg_contrast: float = 0.0
    std_contrast: float = 0.0
    avg_saturation: float = 0.0
    std_saturation: float = 0.0
    dominant_colors: list[str] = Field(default_factory=list)
    color_tone_label: Literal["warm", "cool", "vibrant", "high_contrast", "neutral"] = "neutral"
    camera_motion_level: Literal["static", "subtle", "dynamic"] = "static"
    mean_motion_magnitude: float = 0.0
    zoom_events_count: int = 0
    zoom_events_per_min: float = 0.0
    zoom_timestamps: list[float] = Field(default_factory=list)
    aspect_ratio: str = "16:9"
    sampled_frames: int = 0


class WordTimestamp(BaseModel):
    """Word-level ASR timestamp."""

    word: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class TranscriptSegment(BaseModel):
    """Utterance-level ASR segment containing word timestamps."""

    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)


class SilenceInterval(BaseModel):
    """Detected silence gap in audio."""

    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    duration_sec: float = Field(ge=0.0)


class AudioAnalysisMetrics(BaseModel):
    """Audio loudness, beat, ducking, fade, silence, and ASR metrics."""

    has_audio: bool = False
    duration_sec: float = 0.0
    loudness_lufs: float = -70.0
    peak_db: float = -70.0
    rms_db: float = -70.0
    estimated_bpm: float = 0.0
    beat_timestamps: list[float] = Field(default_factory=list)
    ducking_detected: bool = False
    ducking_strength_db: float = 0.0
    fade_in_detected: bool = False
    fade_in_sec: float = 0.0
    fade_out_detected: bool = False
    fade_out_sec: float = 0.0
    silence_intervals: list[SilenceInterval] = Field(default_factory=list)
    speech_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    transcript_text: str = ""
    transcript_segments: list[TranscriptSegment] = Field(default_factory=list)
    words: list[WordTimestamp] = Field(default_factory=list)
    asr_backend: str = "none"
    language: str = "unknown"


class SubtitleAnalysisMetrics(BaseModel):
    """Subtitle stream and visual text region analysis."""

    has_embedded_subtitles: bool = False
    embedded_tracks: list[dict[str, Any]] = Field(default_factory=list)
    visual_text_detected: bool = False
    estimated_position: Literal["top", "middle", "lower_center_safe", "none"] = "none"
    margin_bottom_ratio: float = 0.18
    highlight_colors: list[str] = Field(default_factory=list)
    text_presence_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_wps: float = 0.0
    max_words_per_line_est: int = 4


class VideoAnalysisResult(BaseModel):
    """Complete 4-part Video Analysis output."""

    video_path: str
    analyzed_at: datetime
    metadata: VideoTechnicalMetadata
    visual: VisualAnalysisMetrics
    editing: EditingMetrics
    audio: AudioAnalysisMetrics
    subtitle: SubtitleAnalysisMetrics
    analysis_duration_sec: float = 0.0


class AnalyzeVideoRequest(BaseModel):
    """Request to run VideoAnalyzer on a workspace or local video file."""

    video_path: str = Field(min_length=1, max_length=500)
    enable_asr: bool = True
    save_report: bool = True
