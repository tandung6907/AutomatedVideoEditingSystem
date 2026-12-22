"""Pydantic v2 schemas for the CapCut-style manual multi-track timeline editor."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

TransitionType = Literal[
    "none",
    "fade",
    "fadeblack",
    "wipeleft",
    "wiperight",
    "slideleft",
    "dissolve",
]

FilterPreset = Literal[
    "none",
    "warm",
    "cool",
    "vivid",
    "cinematic",
    "bw",
    "vintage",
]

TextAnimation = Literal["none", "fade", "pop", "slide_up", "slide_left"]
TextAlign = Literal["left", "center", "right"]
OverlayKind = Literal["image", "video", "blur"]
FitMode = Literal["crop", "pad", "blur_bg"]
SplitScreenMode = Literal["none", "horizontal", "vertical"]
ExportResolution = Literal["540p", "720p", "1080p", "2k", "4k"]
ExportQuality = Literal["low", "medium", "high"]
ExportCodec = Literal["h264", "h265"]
OutputFormat = Literal["mp4", "gif", "mp3", "wav"]


class TimelineClip(BaseModel):
    """A trimmed video clip segment placed sequentially on the main video track."""

    id: str = Field(min_length=1, max_length=64)
    source_path: str = Field(min_length=1, max_length=500)
    start_sec: float = Field(default=0.0, ge=0.0)
    end_sec: float = Field(gt=0.0)
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    muted: bool = False
    reverse: bool = False
    freeze_frame: bool = False
    transition_in: TransitionType = "none"
    transition_duration_sec: float = Field(default=0.4, ge=0.1, le=2.0)
    filter_preset: FilterPreset = "none"
    brightness: float = Field(default=0.0, ge=-0.5, le=0.5)
    contrast: float = Field(default=1.0, ge=0.5, le=2.0)
    saturation: float = Field(default=1.0, ge=0.0, le=2.5)
    temperature: float = Field(default=0.0, ge=-0.5, le=0.5)
    sharpen: float = Field(default=0.0, ge=0.0, le=2.0)
    vignette: bool = False
    film_grain: float = Field(default=0.0, ge=0.0, le=30.0)
    shake: bool = False
    lut_path: str = Field(default="", max_length=300)
    zoom: float = Field(default=1.0, ge=1.0, le=3.0)
    pan_x: float = Field(default=0.0, ge=-50.0, le=50.0)
    pan_y: float = Field(default=0.0, ge=-50.0, le=50.0)
    rotation: Literal[0, 90, 180, 270] = 0
    flip_h: bool = False
    chroma_key_enabled: bool = False
    chroma_key_color: str = Field(default="#00FF00", max_length=16)
    chroma_key_similarity: float = Field(default=0.25, ge=0.05, le=0.6)
    chroma_key_bg_color: str = Field(default="#111827", max_length=16)

    @model_validator(mode="after")
    def _validate_range(self) -> TimelineClip:
        if self.end_sec <= self.start_sec:
            raise ValueError("end_sec phải lớn hơn start_sec.")
        return self


class TimelineOverlayItem(BaseModel):
    """A picture-in-picture image/logo/sticker, video overlay, or blur censor box."""

    id: str = Field(min_length=1, max_length=64)
    kind: OverlayKind = "image"
    source_path: str = Field(default="", max_length=500)
    start_sec: float = Field(default=0.0, ge=0.0)
    end_sec: float = Field(gt=0.0)
    x_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    y_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    width_pct: float = Field(default=28.0, ge=5.0, le=100.0)
    height_pct: float = Field(default=20.0, ge=5.0, le=100.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    blur_strength: int = Field(default=16, ge=4, le=40)

    @model_validator(mode="after")
    def _validate_range(self) -> TimelineOverlayItem:
        if self.end_sec <= self.start_sec:
            raise ValueError("end_sec phải lớn hơn start_sec.")
        return self


class TimelineTextOverlay(BaseModel):
    """A positioned styled text overlay or editable auto-caption on the timeline."""

    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=240)
    start_sec: float = Field(default=0.0, ge=0.0)
    end_sec: float = Field(gt=0.0)
    x_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    y_pct: float = Field(default=82.0, ge=0.0, le=100.0)
    font_size: int = Field(default=44, ge=14, le=120)
    font_name: str = Field(default="", max_length=120)
    color: str = Field(default="#FFFFFF", max_length=16)
    bg_color: str = Field(default="#000000", max_length=16)
    bg_opacity: float = Field(default=0.45, ge=0.0, le=1.0)
    stroke_color: str = Field(default="#000000", max_length=16)
    stroke_width: int = Field(default=0, ge=0, le=12)
    shadow: bool = True
    align: TextAlign = "center"
    animation: TextAnimation = "none"
    bold: bool = True

    @model_validator(mode="after")
    def _validate_range(self) -> TimelineTextOverlay:
        if self.end_sec <= self.start_sec:
            raise ValueError("end_sec phải lớn hơn start_sec.")
        return self


class TimelineAudioTrack(BaseModel):
    """A background music, SFX, detached audio, or voiceover track mixed onto the timeline."""

    id: str = Field(min_length=1, max_length=64)
    source_path: str = Field(min_length=1, max_length=500)
    start_sec: float = Field(default=0.0, ge=0.0)
    trim_start_sec: float = Field(default=0.0, ge=0.0)
    duration_sec: float | None = Field(default=None, gt=0.0)
    volume: float = Field(default=0.25, ge=0.0, le=1.5)
    fade_in_sec: float = Field(default=0.5, ge=0.0, le=5.0)
    fade_out_sec: float = Field(default=0.8, ge=0.0, le=5.0)
    loop: bool = True
    ducking: bool = False


class TimelineRenderRequest(BaseModel):
    """Full manual multi-track timeline render payload."""

    clips: list[TimelineClip] = Field(min_length=1, max_length=60)
    overlays: list[TimelineOverlayItem] = Field(default_factory=list, max_length=40)
    text_overlays: list[TimelineTextOverlay] = Field(default_factory=list, max_length=120)
    audio_tracks: list[TimelineAudioTrack] = Field(default_factory=list, max_length=16)
    target_aspect_ratio: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
    fit_mode: FitMode = "crop"
    split_screen: SplitScreenMode = "none"
    resolution: ExportResolution = "1080p"
    quality: ExportQuality = "high"
    codec: ExportCodec = "h264"
    output_format: OutputFormat = "mp4"
    fps: int = Field(default=30, ge=15, le=60)
    preview: bool = False
    auto_export: bool = False
    output_name: str | None = Field(default=None, max_length=120)


class TimelineRenderResponse(BaseModel):
    """Result metadata returned after rendering a manual timeline."""

    status: str = "completed"
    output_path: str
    exported_path: str | None = None
    filename: str
    width: int
    height: int
    duration_sec: float
    clip_count: int
    overlay_count: int = 0
    text_count: int
    audio_track_count: int
    output_format: str = "mp4"
    size_bytes: int


class TimelineProjectSaveRequest(BaseModel):
    """Save or update a user's manual timeline draft project."""

    project_id: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    state: dict[str, Any] = Field(default_factory=dict)


class TimelineAutoCaptionsRequest(BaseModel):
    """Generate editable caption blocks mapped onto the current manual timeline."""

    clips: list[TimelineClip] = Field(min_length=1, max_length=60)
    language: str | None = Field(default="vi", max_length=16)
    max_words_per_caption: int = Field(default=6, ge=2, le=14)


class TimelineCoverRequest(BaseModel):
    """Extract a JPEG cover/thumbnail frame from a user video."""

    video_path: str = Field(min_length=1, max_length=500)
    time_sec: float = Field(default=0.0, ge=0.0)
    filename: str | None = Field(default=None, max_length=120)


class TimelineAiSuggestRequest(BaseModel):
    """Request structured, user-confirmable editing suggestions for a manual timeline."""

    clips: list[TimelineClip] = Field(min_length=1, max_length=60)
    prompt: str = Field(default="", max_length=600)
    target_aspect_ratio: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
