"""Comprehensive tests for the full CapCut-style Manual Multi-Track Timeline Editor."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin
from core.quick_editor import QuickVideoEditor
from core.timeline_editor import TimelineEditor
from schemas.timeline import (
    TimelineAudioTrack,
    TimelineClip,
    TimelineOverlayItem,
    TimelineRenderRequest,
    TimelineTextOverlay,
)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _make_clip(path: Path, *, duration_sec: float = 4.0, color: str = "blue", with_audio: bool = True) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"color=c={color}:s=320x240:r=24:d={duration_sec}",
    ]
    if with_audio:
        cmd.extend(["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration_sec}"])
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
    if with_audio:
        cmd.extend(["-c:a", "aac", "-shortest"])
    cmd.append(str(path))
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"FFmpeg fixture failed: {proc.stderr}"


def _make_png_badge(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.1",
            "-frames:v", "1",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"FFmpeg png fixture failed: {proc.stderr}"


def _make_bgm(path: Path, *, duration_sec: float = 3.0) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=44100:duration={duration_sec}",
            "-c:a", "pcm_s16le",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg bgm fixture failed: {proc.stderr}"


def _build_isolated_app(tmp_path: Path, monkeypatch):
    import api.server as server_module

    db_file = tmp_path / "timeline_test.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    memory_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    for d in (profiles_root, input_root, output_root, memory_root, assets_root / "bgm", assets_root / "sfx"):
        d.mkdir(parents=True, exist_ok=True)

    _make_bgm(assets_root / "bgm" / "test_loop.wav", duration_sec=2.5)
    _make_bgm(assets_root / "sfx" / "pop.wav", duration_sec=0.6)

    class IsolatedSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore", populate_by_name=True)
        anthropic_api_key: str = ""
        require_email_verification: bool = False

        @property
        def resolved_database_url(self) -> str:
            return f"sqlite:///{db_file.as_posix()}"

        @property
        def runtime_config_path(self) -> Path:
            return runtime_cfg

        @property
        def profiles_dir(self) -> Path:
            return profiles_root

        @property
        def input_dir(self) -> Path:
            return input_root

        @property
        def output_dir(self) -> Path:
            return output_root

        @property
        def memory_dir(self) -> Path:
            return memory_root

        @property
        def assets_dir(self) -> Path:
            return assets_root

    monkeypatch.setattr(server_module, "get_settings", lambda: IsolatedSettings())
    return server_module.create_app()


def test_timeline_editor_render_full_features_and_filmstrip(tmp_path: Path) -> None:
    clip_a = tmp_path / "clip_a.mp4"
    clip_b = tmp_path / "clip_b_silent.mp4"
    badge_png = tmp_path / "badge.png"
    bgm = tmp_path / "bgm.wav"
    out_mp4 = tmp_path / "edited_out.mp4"

    _make_clip(clip_a, duration_sec=4.0, color="navy", with_audio=True)
    _make_clip(clip_b, duration_sec=3.0, color="teal", with_audio=False)
    _make_png_badge(badge_png)
    _make_bgm(bgm, duration_sec=2.0)

    editor = TimelineEditor()
    qe = QuickVideoEditor()

    req = TimelineRenderRequest(
        clips=[
            TimelineClip(
                id="c1",
                source_path=str(clip_b),
                start_sec=0.5,
                end_sec=2.0,
                speed=1.0,
                muted=True,
                filter_preset="warm",
                rotation=90,
                temperature=0.1,
                vignette=True,
            ),
            TimelineClip(
                id="c2",
                source_path=str(clip_a),
                start_sec=0.5,
                end_sec=3.5,
                speed=1.5,
                volume=0.8,
                transition_in="fade",
                transition_duration_sec=0.3,
                filter_preset="cinematic",
                brightness=0.05,
                contrast=1.1,
                saturation=1.2,
                sharpen=0.6,
                film_grain=5,
                zoom=1.25,
                pan_x=10.0,
                pan_y=-8.0,
                flip_h=True,
            ),
        ],
        overlays=[
            TimelineOverlayItem(
                id="ov1",
                kind="image",
                source_path=str(badge_png),
                start_sec=0.0,
                end_sec=2.0,
                x_pct=80.0,
                y_pct=15.0,
                width_pct=18.0,
                opacity=0.9,
            ),
            TimelineOverlayItem(
                id="ov2",
                kind="blur",
                start_sec=0.2,
                end_sec=2.2,
                x_pct=50.0,
                y_pct=50.0,
                width_pct=25.0,
                height_pct=18.0,
                blur_strength=14,
            ),
        ],
        text_overlays=[
            TimelineTextOverlay(
                id="t1",
                text="Xin chào Framemint!",
                start_sec=0.2,
                end_sec=2.5,
                x_pct=50.0,
                y_pct=80.0,
                font_size=40,
                color="#FFFFFF",
                bg_color="#000000",
                bg_opacity=0.55,
                stroke_color="#000000",
                stroke_width=2,
                shadow=True,
                animation="fade",
            )
        ],
        audio_tracks=[
            TimelineAudioTrack(
                id="a1",
                source_path=str(bgm),
                start_sec=0.0,
                volume=0.25,
                fade_in_sec=0.2,
                fade_out_sec=0.3,
                loop=True,
            )
        ],
        target_aspect_ratio="9:16",
        fit_mode="blur_bg",
        fps=24,
        preview=True,
    )

    result = editor.render_timeline(
        req,
        resolved_clip_paths={"c1": clip_b, "c2": clip_a},
        resolved_audio_paths={"a1": bgm},
        resolved_overlay_paths={"ov1": badge_png},
        output_path=out_mp4,
    )

    assert out_mp4.is_file()
    assert result["width"] == 540
    assert result["height"] == 960
    assert result["clip_count"] == 2
    assert result["overlay_count"] == 2
    assert result["text_count"] == 1
    assert result["audio_track_count"] == 1
    assert 2.6 <= result["duration_sec"] <= 3.8

    probed = qe.info(out_mp4)
    assert probed["has_audio"] is True

    # Filmstrip caching
    cache_dir = tmp_path / "thumbs"
    strip_1 = editor.generate_filmstrip(clip_a, cache_dir, frames=6, thumb_height=48)
    strip_2 = editor.generate_filmstrip(clip_a, cache_dir, frames=6, thumb_height=48)
    assert strip_1.is_file() and strip_1 == strip_2
    assert strip_1.read_bytes()[:2] == b"\xff\xd8"

    # Real waveform extraction (with audio & silent clip)
    wf_dir = tmp_path / "wf"
    wf_a = editor.extract_waveform(clip_a, wf_dir, bins=64)
    assert wf_a["has_audio"] is True
    assert len(wf_a["peaks"]) == 64
    assert max(wf_a["peaks"]) > 0.5
    wf_b = editor.extract_waveform(clip_b, wf_dir, bins=64)
    assert wf_b["has_audio"] is False
    assert max(wf_b["peaks"]) == 0.0

    # Cover JPEG extraction
    cover_jpg = tmp_path / "cover.jpg"
    cov = editor.extract_cover_frame(clip_a, cover_jpg, time_sec=1.0)
    assert cover_jpg.is_file() and cov["size_bytes"] > 0
    assert cover_jpg.read_bytes()[:2] == b"\xff\xd8"


def test_timeline_editor_reverse_freeze_chromakey_splitscreen_and_formats(tmp_path: Path) -> None:
    clip_green = tmp_path / "green.mp4"
    clip_c = tmp_path / "clip_c.mp4"
    _make_clip(clip_green, duration_sec=2.0, color="green", with_audio=True)
    _make_clip(clip_c, duration_sec=2.0, color="orange", with_audio=True)

    editor = TimelineEditor()

    # Reverse + Chroma Key + Freeze Frame + Split Screen Horizontal -> MP4
    out_split = tmp_path / "split.mp4"
    req_split = TimelineRenderRequest(
        clips=[
            TimelineClip(
                id="g1",
                source_path=str(clip_green),
                start_sec=0.0,
                end_sec=1.5,
                chroma_key_enabled=True,
                chroma_key_color="#00FF00",
                chroma_key_bg_color="#111827",
                reverse=True,
            ),
            TimelineClip(
                id="f1",
                source_path=str(clip_c),
                start_sec=0.2,
                end_sec=1.7,
                freeze_frame=True,
            ),
        ],
        target_aspect_ratio="16:9",
        split_screen="horizontal",
        preview=True,
        fps=20,
    )
    res_split = editor.render_timeline(
        req_split,
        resolved_clip_paths={"g1": clip_green, "f1": clip_c},
        resolved_audio_paths={},
        output_path=out_split,
    )
    assert out_split.is_file() and res_split["width"] == 960 and res_split["height"] == 540

    # Export GIF, MP3, WAV
    for fmt in ("gif", "mp3", "wav"):
        out_f = tmp_path / f"export.{fmt}"
        req_f = TimelineRenderRequest(
            clips=[TimelineClip(id="x1", source_path=str(clip_c), start_sec=0.0, end_sec=1.0)],
            target_aspect_ratio="1:1",
            output_format=fmt,
            preview=True,
            fps=15,
        )
        r = editor.render_timeline(
            req_f,
            resolved_clip_paths={"x1": clip_c},
            resolved_audio_paths={},
            output_path=out_f,
        )
        assert out_f.is_file() and out_f.stat().st_size > 0
        assert r["output_format"] == fmt


def test_timeline_api_full_suite_permissions_projects_uploads_and_ui(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # UI contains extended CapCut controls & bindings
        html = client.get("/").text
        js = client.get("/static/app.js").text
        for elem_id in (
            "inspector-tab-manual",
            "btn-timeline-cut",
            "btn-timeline-freeze",
            "btn-timeline-detach-audio",
            "btn-timeline-add-overlay",
            "btn-timeline-add-blur",
            "btn-timeline-auto-captions",
            "btn-timeline-record-voice",
            "btn-timeline-add-sfx",
            "btn-timeline-snap",
            "btn-save-project",
            "btn-open-projects",
            "btn-extract-cover",
            "timeline-track-overlays",
            "timeline-waveform-canvas",
            "timeline-labels-text",
            "timeline-labels-overlay",
            "timeline-labels-audio",
            "manual-output-format",
            "manual-split-screen",
            "manual-resolution",
        ):
            assert elem_id in html, f"Missing UI element {elem_id}"
        for api_path in (
            "/api/studio/timeline/render",
            "/api/studio/timeline/thumbnails",
            "/api/studio/timeline/waveform",
            "/api/studio/timeline/assets",
            "/api/studio/timeline/auto-captions",
            "/api/studio/timeline/cover",
            "/api/studio/timeline/projects",
            "/api/studio/overlay/upload",
            "/api/studio/audio/upload",
        ):
            assert api_path in js, f"Missing JS binding {api_path}"
        for js_symbol in (
            "getVideoClipsDuration",
            "computeClipSourceTime",
            "ensureTimelinePreviewMode",
            "btn-edit-out",
            "findAvailableTrackIndex",
            "normalizeLaneIndices",
            "moveItemToSeparateLane",
        ):
            assert js_symbol in js, f"Missing JS helper {js_symbol}"

        reg_a = client.post(
            "/api/auth/register",
            json={
                "username": "tl_viewer_a",
                "email": "tla@example.com",
                "full_name": "Viewer A",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        reg_b = client.post(
            "/api/auth/register",
            json={
                "username": "tl_editor_b",
                "email": "tlb@example.com",
                "full_name": "Editor B",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert reg_a.status_code == 201 and reg_b.status_code == 201
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
        uid_b = reg_b.json()["user"]["id"]

        admin_login = client.post("/api/auth/login", json={"identifier": "admin", "password": "Admin@123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        assert client.patch(
            f"/api/admin/users/{uid_b}/role",
            json={"role": "editor"},
            headers=admin_headers,
        ).status_code == 200

        # Upload clip, PNG overlay & voiceover audio for editor B
        clip_path = tmp_path / "b_source.mp4"
        png_path = tmp_path / "logo.png"
        wav_path = tmp_path / "voice.wav"
        _make_clip(clip_path, duration_sec=3.0, color="purple", with_audio=True)
        _make_png_badge(png_path)
        _make_bgm(wav_path, duration_sec=1.2)

        with clip_path.open("rb") as fh:
            up = client.post("/api/videos/upload", files={"file": ("b_source.mp4", fh, "video/mp4")}, headers=headers_b)
        assert up.status_code == 201
        b_rel = up.json()["relative_path"]

        with png_path.open("rb") as fh:
            up_ov = client.post("/api/studio/overlay/upload", files={"file": ("logo.png", fh, "image/png")}, headers=headers_b)
        assert up_ov.status_code == 201
        ov_rel = up_ov.json()["relative_path"]

        with wav_path.open("rb") as fh:
            up_au = client.post("/api/studio/audio/upload", files={"file": ("voice.wav", fh, "audio/wav")}, headers=headers_b)
        assert up_au.status_code == 201
        au_rel = up_au.json()["relative_path"]

        # Permissions & cross-user isolation
        assert client.post(
            "/api/studio/timeline/render",
            headers=headers_a,
            json={"clips": [{"id": "c1", "source_path": b_rel, "start_sec": 0, "end_sec": 1}]},
        ).status_code == 403
        assert client.get(
            "/api/studio/timeline/thumbnails",
            params={"path": b_rel, "token": reg_a.json()["access_token"]},
        ).status_code == 403
        assert client.get(
            "/api/studio/timeline/waveform",
            params={"path": b_rel, "token": reg_a.json()["access_token"]},
        ).status_code == 403

        # Assets, Filmstrip, Waveform, Cover, Auto-Captions
        assets_res = client.get("/api/studio/timeline/assets", headers=headers_b)
        assert assets_res.status_code == 200
        assert "test_loop.wav" in assets_res.json()["bgm"]
        assert "pop.wav" in assets_res.json()["sfx"]
        assert ov_rel in assets_res.json()["overlays"]
        assert au_rel in assets_res.json()["voiceovers"]

        ok_thumb = client.get("/api/studio/timeline/thumbnails", params={"path": b_rel, "frames": 5, "token": reg_b.json()["access_token"]})
        assert ok_thumb.status_code == 200 and ok_thumb.content[:2] == b"\xff\xd8"

        wf_res = client.get("/api/studio/timeline/waveform", params={"path": b_rel, "bins": 48}, headers=headers_b)
        assert wf_res.status_code == 200 and wf_res.json()["has_audio"] is True

        # Streaming read-only assets/sfx works while path traversal stays blocked
        assert client.get("/api/media/stream", params={"path": "assets/sfx/pop.wav"}, headers=headers_b).status_code == 200
        assert client.get("/api/media/stream", params={"path": "../.env"}, headers=headers_b).status_code in (403, 404)

        cov_res = client.post("/api/studio/timeline/cover", headers=headers_b, json={"video_path": b_rel, "time_sec": 0.5})
        assert cov_res.status_code == 200 and Path(cov_res.json()["output_path"]).is_file()

        cap_res = client.post(
            "/api/studio/timeline/auto-captions",
            headers=headers_b,
            json={"clips": [{"id": "c1", "source_path": b_rel, "start_sec": 0.0, "end_sec": 2.0}]},
        )
        assert cap_res.status_code == 200 and "captions" in cap_res.json()

        # Draft Projects CRUD
        save_p = client.post(
            "/api/studio/timeline/projects",
            headers=headers_b,
            json={"name": "Draft 1", "state": {"clips": [{"id": "c1"}], "textOverlays": []}},
        )
        assert save_p.status_code == 201
        pid = save_p.json()["project_id"]
        list_p = client.get("/api/studio/timeline/projects", headers=headers_b)
        assert list_p.status_code == 200 and list_p.json()["count"] == 1
        assert client.get(f"/api/studio/timeline/projects/{pid}", headers=headers_b).json()["name"] == "Draft 1"
        assert client.delete(f"/api/studio/timeline/projects/{pid}", headers=headers_b).status_code == 200
        assert client.get("/api/studio/timeline/projects", headers=headers_b).json()["count"] == 0

        # Full render with overlay + detached/voiceover audio + SFX + blur_bg + rich text
        render_res = client.post(
            "/api/studio/timeline/render",
            headers=headers_b,
            json={
                "clips": [
                    {"id": "c1", "source_path": b_rel, "start_sec": 0.0, "end_sec": 1.2, "filter_preset": "vivid"},
                    {"id": "c2", "source_path": b_rel, "start_sec": 1.6, "end_sec": 2.8, "speed": 1.2},
                ],
                "overlays": [
                    {"id": "ov1", "kind": "image", "source_path": ov_rel, "start_sec": 0.0, "end_sec": 1.2, "width_pct": 20},
                ],
                "text_overlays": [
                    {"id": "t1", "text": "Cắt ghép CapCut", "start_sec": 0.0, "end_sec": 1.8, "stroke_width": 2, "animation": "slide_up"}
                ],
                "audio_tracks": [
                    {"id": "a1", "source_path": "test_loop.wav", "volume": 0.2, "loop": True},
                    {"id": "a2", "source_path": au_rel, "start_sec": 0.2, "volume": 0.8, "loop": False},
                ],
                "target_aspect_ratio": "16:9",
                "fit_mode": "blur_bg",
                "preview": True,
                "output_name": "my_capcut_edit",
            },
        )
        assert render_res.status_code == 200, render_res.text
        body = render_res.json()
        assert body["status"] == "completed" and body["width"] == 960 and body["height"] == 540
        assert Path(body["output_path"]).is_file()

        hist = client.get("/api/videos/exported", headers=headers_b).json()
        assert any(v["filename"] == body["filename"] for v in hist["videos"])
    finally:
        app.state.db.dispose()


def test_timeline_editor_cut_end_and_cut_middle_with_long_audio_and_overlays(tmp_path: Path) -> None:
    src = tmp_path / "source_4s.mp4"
    detached = tmp_path / "detached_4s.wav"
    _make_clip(src, duration_sec=4.0, color="navy", with_audio=True)
    _make_bgm(detached, duration_sec=4.0)

    editor = TimelineEditor()
    qe = QuickVideoEditor()

    # End-cut with detached audio, SFX starting past the cut, blur & text overlays extending past the cut
    for preview_flag in (True, False):
        out_end = tmp_path / f"cut_end_{'prev' if preview_flag else 'full'}.mp4"
        req_end = TimelineRenderRequest(
            clips=[TimelineClip(id="c1", source_path=str(src), start_sec=0.0, end_sec=2.2, muted=True)],
            overlays=[
                TimelineOverlayItem(
                    id="ov1",
                    kind="blur",
                    start_sec=0.0,
                    end_sec=3.5,
                    x_pct=50.0,
                    y_pct=50.0,
                    width_pct=30.0,
                    height_pct=20.0,
                )
            ],
            text_overlays=[
                TimelineTextOverlay(
                    id="t_past",
                    text="Past the cut",
                    start_sec=3.0,
                    end_sec=3.8,
                )
            ],
            audio_tracks=[
                TimelineAudioTrack(
                    id="a_long",
                    source_path=str(detached),
                    start_sec=0.0,
                    duration_sec=4.0,
                    volume=0.8,
                    loop=False,
                ),
                TimelineAudioTrack(
                    id="a_past",
                    source_path=str(detached),
                    start_sec=3.0,
                    duration_sec=0.8,
                    volume=0.6,
                    loop=False,
                ),
            ],
            target_aspect_ratio="16:9",
            fps=24,
            preview=preview_flag,
        )
        res_end = editor.render_timeline(
            req_end,
            resolved_clip_paths={"c1": src},
            resolved_audio_paths={"a_long": detached, "a_past": detached},
            output_path=out_end,
        )
        assert out_end.is_file()
        assert 2.05 <= res_end["duration_sec"] <= 2.45
        probed_end = qe.info(out_end)
        assert 2.05 <= probed_end["duration_sec"] <= 2.45
        assert probed_end["has_audio"] is True

    # Mid-cut without transition: [0.0..1.2] + [2.6..4.0] => ~2.6s
    out_mid = tmp_path / "cut_mid.mp4"
    req_mid = TimelineRenderRequest(
        clips=[
            TimelineClip(id="c1", source_path=str(src), start_sec=0.0, end_sec=1.2),
            TimelineClip(id="c2", source_path=str(src), start_sec=2.6, end_sec=4.0),
        ],
        target_aspect_ratio="16:9",
        fps=24,
        preview=True,
    )
    res_mid = editor.render_timeline(
        req_mid,
        resolved_clip_paths={"c1": src, "c2": src},
        resolved_audio_paths={},
        output_path=out_mid,
    )
    assert out_mid.is_file()
    assert 2.4 <= res_mid["duration_sec"] <= 2.85
    probed_mid = qe.info(out_mid)
    assert 2.4 <= probed_mid["duration_sec"] <= 2.85
    assert probed_mid["has_audio"] is True

    # Mid-cut with 0.3s fade transition: ~2.3s
    out_mid_fade = tmp_path / "cut_mid_fade.mp4"
    req_mid_fade = TimelineRenderRequest(
        clips=[
            TimelineClip(id="c1", source_path=str(src), start_sec=0.0, end_sec=1.2),
            TimelineClip(
                id="c2",
                source_path=str(src),
                start_sec=2.6,
                end_sec=4.0,
                transition_in="fade",
                transition_duration_sec=0.3,
            ),
        ],
        target_aspect_ratio="16:9",
        fps=24,
        preview=True,
    )
    res_mid_fade = editor.render_timeline(
        req_mid_fade,
        resolved_clip_paths={"c1": src, "c2": src},
        resolved_audio_paths={},
        output_path=out_mid_fade,
    )
    assert out_mid_fade.is_file()
    assert 2.1 <= res_mid_fade["duration_sec"] <= 2.55
    probed_mid_fade = qe.info(out_mid_fade)
    assert 2.1 <= probed_mid_fade["duration_sec"] <= 2.55
    assert probed_mid_fade["has_audio"] is True


def test_local_mode_auth_and_source_protection_headers(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # Default: local_mode is False -> /api/auth/local-login rejected with 403
        resp_root = client.get("/")
        assert resp_root.status_code == 200
        assert resp_root.headers.get("X-Robots-Tag") == "noindex, nofollow"
        assert "source-guard.js" in resp_root.text
        assert "btn-open-system-modal" in resp_root.text
        assert "btn-toggle-safezone" in resp_root.text
        assert "subtitle-editor-list" in resp_root.text
        assert "btn-ai-suggest-timeline" in resp_root.text
        assert "manual-render-progress" in resp_root.text
        assert '"local_mode": false' in resp_root.text
        assert '"protect_web_source": true' in resp_root.text

        # Static sensitive files blocked (404), real JS allowed (200)
        assert client.get("/static/app.js.map").status_code == 404
        assert client.get("/static/secret.env").status_code == 404
        assert client.get("/static/main.py").status_code == 404
        assert client.get("/static/dump.sql").status_code == 404
        assert client.get("/static/.hidden").status_code == 404
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/static/source-guard.js").status_code == 200

        assert client.post("/api/auth/local-login").status_code == 403

        # Enable local_mode on localhost -> auto-login returns admin JWT
        app.state.ctx.settings.local_mode = True
        app.state.ctx.settings.api_host = "127.0.0.1"
        local_html = client.get("/").text
        assert '"local_mode": true' in local_html
        ll = client.post("/api/auth/local-login")
        assert ll.status_code == 200
        ll_data = ll.json()
        assert ll_data["access_token"]
        assert ll_data["user"]["role"] == "admin"

        # Non-localhost host disables local_mode even if flag is True
        app.state.ctx.settings.api_host = "0.0.0.0"
        assert client.post("/api/auth/local-login").status_code == 403
    finally:
        app.state.db.engine.dispose()


def test_timeline_async_render_ducking_cancel_diagnostics_and_ai_suggest(tmp_path: Path, monkeypatch) -> None:
    import threading
    import time

    from core.timeline_editor import TimelineRenderCancelledError

    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        admin_login = client.post("/api/auth/login", json={"identifier": "admin", "password": "Admin@123"})
        assert admin_login.status_code == 200
        token = admin_login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        src = tmp_path / "duck_src.mp4"
        _make_clip(src, duration_sec=2.4, color="teal", with_audio=True)
        with src.open("rb") as fh:
            up = client.post("/api/videos/upload", files={"file": ("duck_src.mp4", fh, "video/mp4")}, headers=headers)
        assert up.status_code == 201
        src_rel = up.json()["relative_path"]

        # 1. Async render with Audio Ducking enabled
        req_body = {
            "clips": [{"id": "c1", "source_path": src_rel, "start_sec": 0.0, "end_sec": 2.0}],
            "audio_tracks": [
                {
                    "id": "a1",
                    "source_path": "assets/bgm/test_loop.wav",
                    "start_sec": 0.0,
                    "volume": 0.35,
                    "ducking": True,
                }
            ],
            "target_aspect_ratio": "16:9",
            "preview": True,
            "fps": 20,
        }
        q_resp = client.post("/api/studio/timeline/render-async", json=req_body, headers=headers)
        assert q_resp.status_code == 202
        render_id = q_resp.json()["render_id"]

        final_job = None
        for _ in range(120):
            poll = client.get(f"/api/studio/timeline/render-jobs/{render_id}", headers=headers)
            assert poll.status_code == 200
            final_job = poll.json()
            if final_job["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(0.15)
        assert final_job is not None and final_job["status"] == "completed", f"Async render failed: {final_job}"
        assert final_job["progress_pct"] == 100.0
        assert final_job["result"]["output_format"] == "mp4"

        # 2. SSE events endpoint reachable with ?token=...
        sse_resp = client.get(f"/api/studio/timeline/render-jobs/{render_id}/events?token={token}")
        assert sse_resp.status_code == 200
        assert "text/event-stream" in sse_resp.headers.get("content-type", "")
        assert '"status": "completed"' in sse_resp.text

        # 3. Direct cancellation unit test via cancel_event
        cancel_ev = threading.Event()
        cancel_ev.set()
        editor = TimelineEditor()
        try:
            editor.render_timeline(
                TimelineRenderRequest(
                    clips=[TimelineClip(id="c1", source_path=str(src), start_sec=0.0, end_sec=1.5)],
                    preview=True,
                ),
                resolved_clip_paths={"c1": src},
                resolved_audio_paths={},
                output_path=tmp_path / "should_cancel.mp4",
                cancel_event=cancel_ev,
            )
            raise AssertionError("Expected TimelineRenderCancelledError")
        except TimelineRenderCancelledError:
            pass

        # 4. System diagnostics & safe cache cleanup
        u_out = app.state.ctx.settings.output_dir / f"user_{admin_login.json()['user']['id']}"
        thumbs_dir = u_out / ".thumbs"
        thumbs_dir.mkdir(parents=True, exist_ok=True)
        (thumbs_dir / "dummy.jpg").write_bytes(b"12345")
        diag = client.get("/api/system/diagnostics", headers=headers)
        assert diag.status_code == 200
        djson = diag.json()
        assert djson["cache"]["files"] >= 1
        assert "disk" in djson and "ffmpeg_available" in djson

        # Record count of rendered mp4 files before cleanup
        mp4_before = [p.name for p in u_out.glob("*.mp4")]
        clean = client.post("/api/system/cache/cleanup", headers=headers)
        assert clean.status_code == 200
        assert clean.json()["removed_files"] >= 1
        mp4_after = [p.name for p in u_out.glob("*.mp4")]
        assert mp4_before == mp4_after

        # 5. AI timeline suggestions endpoint
        sug = client.post(
            "/api/studio/timeline/ai-suggest",
            json={
                "clips": [{"id": "c1", "source_path": src_rel, "start_sec": 0.0, "end_sec": 2.0}],
                "prompt": "Đổi sang TikTok 9:16, tone cinematic, tốc độ 1.2x, thêm nhạc nền và phụ đề",
                "target_aspect_ratio": "16:9",
            },
            headers=headers,
        )
        assert sug.status_code == 200
        actions = {item["action"] for item in sug.json()["suggestions"]}
        assert {"set_ratio", "set_filter", "set_speed", "add_bgm", "auto_captions"}.issubset(actions)
    finally:
        app.state.db.engine.dispose()
