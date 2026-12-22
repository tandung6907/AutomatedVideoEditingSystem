"""Tests for local smart AI prompt auto-render, save-local export picker, delete isolation, and UI hooks."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin
from core.prompt_parser import parse_prompt_locally
from core.video_generator import build_storyboard_from_prompt, is_create_new_video_prompt

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _make_demo_mp4(path: Path, duration: float = 2.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size=320x240:rate=20:duration={duration}",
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
        ],
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert proc.returncode == 0, proc.stderr


def _build_isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import api.server as server_module

    db_file = tmp_path / "ai_ux_test.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    in_root = tmp_path / "input"
    out_root = tmp_path / "output"
    mem_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    for d in (profiles_root, in_root, out_root, mem_root, assets_root / "bgm", assets_root / "fonts"):
        d.mkdir(parents=True, exist_ok=True)

    for pname in ("sample_viral_tiktok", "podcast_clip", "youtube_longform"):
        src_dir = _PROJECT_ROOT / "profiles" / pname
        if src_dir.is_dir():
            dst = profiles_root / pname
            dst.mkdir(parents=True, exist_ok=True)
            for item in src_dir.iterdir():
                if item.is_file():
                    (dst / item.name).write_bytes(item.read_bytes())

    real_bgm = _PROJECT_ROOT / "assets" / "bgm" / "upbeat_starter_loop.wav"
    if real_bgm.is_file():
        (assets_root / "bgm" / real_bgm.name).write_bytes(real_bgm.read_bytes())

    class IsolatedSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore", populate_by_name=True)
        anthropic_api_key: str = ""
        ai_media_network_enabled: bool = False
        use_gpu: str = "false"
        require_email_verification: bool = False
        email_check_mx: bool = False
        default_register_role: str = "editor"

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
            return in_root

        @property
        def output_dir(self) -> Path:
            return out_root

        @property
        def memory_dir(self) -> Path:
            return mem_root

        @property
        def assets_dir(self) -> Path:
            return assets_root

    monkeypatch.setattr(
        server_module,
        "get_settings",
        lambda: IsolatedSettings(
            require_email_verification=False,
            email_check_mx=False,
            default_register_role="editor",
        ),
    )
    return server_module.create_app()


def test_local_prompt_parser_operations_and_style_pipeline() -> None:
    info = {"file": "demo.mp4", "duration_sec": 12.0}

    p_cut = parse_prompt_locally("Cắt từ 1.5s đến 5s và đổi sang 9:16", info)
    assert p_cut["mode"] == "execute"
    assert p_cut["steps"][0] == {"operation": "cut", "params": {"start": 1.5, "end": 5.0}}
    assert p_cut["steps"][1] == {"operation": "resize", "params": {"preset": "9:16", "mode": "crop"}}

    p_drop = parse_prompt_locally("Bỏ 2 giây cuối, tăng tốc 1.5x, thêm viền đen 1:1", info)
    assert p_drop["steps"][0] == {"operation": "cut", "params": {"start": 0.0, "end": 10.0}}
    assert p_drop["steps"][1] == {"operation": "speed", "params": {"factor": 1.5}}
    assert p_drop["steps"][2] == {"operation": "resize", "params": {"preset": "1:1", "mode": "pad"}}

    p_text = parse_prompt_locally("Chèn chữ 'Mẹo hay hôm nay' ở trên màu vàng", info)
    assert p_text["steps"][0]["operation"] == "text"
    assert p_text["steps"][0]["params"]["text"] == "Mẹo hay hôm nay"
    assert p_text["steps"][0]["params"]["position"] == "top"
    assert p_text["steps"][0]["params"]["color"] == "yellow"

    p_sub = parse_prompt_locally(
        "Cắt khoảng lặng, lồng nhạc nền và gắn phụ đề tiếng Việt",
        info,
        available_bgm=["upbeat_starter_loop.wav"],
    )
    ops = [s["operation"] for s in p_sub["steps"]]
    assert ops == ["remove-silence", "music", "transcribe", "subtitles"]

    p_audio = parse_prompt_locally("Tách âm thanh mp3 từ video", info)
    assert [s["operation"] for s in p_audio["steps"]] == ["audio"]

    p_style = parse_prompt_locally("Dựng tự động video viral tiktok cho tôi", info)
    assert p_style["mode"] == "style_pipeline"
    assert p_style["style_config"]["profile_name"] == "sample_viral_tiktok"
    assert p_style["style_config"]["target_aspect_ratio"] == "9:16"

    p_creative = parse_prompt_locally("Làm video đẹp và hấp dẫn hơn", info, target_aspect_ratio="16:9")
    assert p_creative["mode"] == "style_pipeline"
    assert p_creative["style_config"]["target_aspect_ratio"] == "16:9"


def test_ai_prompt_autorender_fallback_save_local_and_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        studio_svc = app.state.ctx.studio_service

        # Simulate Claude CLI NOT logged in & no API key -> must use local_parser and still render
        monkeypatch.setattr(
            studio_svc.local_cli_bridge,
            "get_status",
            lambda: {
                "enabled": True,
                "available": False,
                "binary": None,
                "logged_in": False,
                "auth_method": "missing",
                "ready": False,
                "hint": "Not logged in",
            },
        )

        # Register editor user A, editor user B, and login admin
        admin_token = client.post(
            "/api/auth/login", json={"identifier": "admin", "password": "Admin@123"}
        ).json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {admin_token}"}

        reg_a = client.post(
            "/api/auth/register",
            json={
                "username": "creator_a",
                "email": "creator_a@example.com",
                "full_name": "Creator A",
                "password": "Password123",
            },
        )
        assert reg_a.status_code == 201
        token_a = reg_a.json()["access_token"]
        hdr_a = {"Authorization": f"Bearer {token_a}"}
        uid_a = reg_a.json()["user"]["id"]

        reg_b = client.post(
            "/api/auth/register",
            json={
                "username": "creator_b",
                "email": "creator_b@example.com",
                "full_name": "Creator B",
                "password": "Password123",
            },
        )
        hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # Verify /api/studio/ai-status reports local_parser_ready
        st_res = client.get("/api/studio/ai-status", headers=hdr_a)
        assert st_res.status_code == 200
        assert st_res.json()["local_parser_ready"] is True
        assert st_res.json()["active_engine"] == "local_parser"

        # Upload sample video for User A and Admin
        demo_src = tmp_path / "demo_src.mp4"
        _make_demo_mp4(demo_src, duration=2.5)
        with demo_src.open("rb") as fh:
            up_a = client.post(
                "/api/videos/upload",
                headers=hdr_a,
                files={"file": ("demo_src.mp4", fh, "video/mp4")},
            )
        assert up_a.status_code == 201
        rel_a = up_a.json()["relative_path"]

        with demo_src.open("rb") as fh:
            up_admin = client.post(
                "/api/videos/upload",
                headers=admin_hdr,
                files={"file": ("admin_src.mp4", fh, "video/mp4")},
            )
        assert up_admin.status_code == 201
        rel_admin = up_admin.json()["relative_path"]

        # 1. Quick-edit prompt without Claude CLI -> renders real 1080x1920 video
        ai_quick = client.post(
            "/api/studio/ai-edit",
            headers=hdr_a,
            json={
                "video_path": rel_a,
                "prompt": "Bỏ 0.5s đầu và chuyển sang 9:16",
                "target_aspect_ratio": "9:16",
                "dry_run": False,
            },
        )
        assert ai_quick.status_code == 200, ai_quick.text
        q_json = ai_quick.json()
        assert q_json["status"] == "completed"
        assert q_json["planner_engine"] == "local_parser"
        assert q_json["is_video"] is True
        assert Path(q_json["output_path"]).is_file()
        assert q_json["final_info"]["video"]["width"] == 1080
        assert q_json["final_info"]["video"]["height"] == 1920

        # 2. Creative style prompt without Claude CLI -> runs full style_pipeline and renders video
        # Avoid real Whisper download during fast unit test by stubbing ASR
        monkeypatch.setattr(
            studio_svc.video_analyzer,
            "_run_asr",
            lambda **_kw: ("", [], [], "disabled", "vi"),
        )
        ai_style = client.post(
            "/api/studio/ai-edit",
            headers=admin_hdr,
            json={
                "video_path": rel_admin,
                "prompt": "Dựng tự động phong cách TikTok viral",
                "target_aspect_ratio": "9:16",
                "preview": True,
                "dry_run": False,
            },
        )
        assert ai_style.status_code == 200, ai_style.text
        s_json = ai_style.json()
        assert s_json["status"] == "completed"
        assert s_json["mode"] == "style_pipeline"
        assert s_json["planner_engine"] == "local_parser"
        assert s_json["is_video"] is True
        rendered_admin_path = Path(s_json["output_path"])
        assert rendered_admin_path.is_file()

        # 3. POST /api/export/save-local: non-admin denied, admin saves to chosen folder & filename
        custom_export_dir = tmp_path / "chosen_destination"
        denied_save = client.post(
            "/api/export/save-local",
            headers=hdr_a,
            json={
                "video_path": q_json["output_path"],
                "target_dir": str(custom_export_dir),
                "filename": "denied.mp4",
            },
        )
        assert denied_save.status_code == 403

        ok_save = client.post(
            "/api/export/save-local",
            headers=admin_hdr,
            json={
                "video_path": str(rendered_admin_path),
                "target_dir": str(custom_export_dir),
                "filename": "my_final_tiktok.mp4",
            },
        )
        assert ok_save.status_code == 200, ok_save.text
        saved_info = ok_save.json()
        assert saved_info["status"] == "saved"
        saved_file = Path(saved_info["saved_path"])
        assert saved_file.is_file()
        assert saved_file.parent == custom_export_dir.resolve()
        assert saved_file.name == "my_final_tiktok.mp4"

        # 4. DELETE /api/videos/file: admin can delete exported file; User B cannot delete User A's file
        del_exported = client.delete(
            f"/api/videos/file?path={saved_file}",
            headers=admin_hdr,
        )
        assert del_exported.status_code == 200, del_exported.text
        assert not saved_file.exists()

        user_a_file = tmp_path / "input" / f"user_{uid_a}" / "demo_src.mp4"
        assert user_a_file.is_file()
        forbidden_del = client.delete(f"/api/videos/file?path={user_a_file}", headers=hdr_b)
        assert forbidden_del.status_code in (403, 404)
        assert user_a_file.is_file()

        ok_del_a = client.delete(f"/api/videos/file?path={rel_a}", headers=hdr_a)
        assert ok_del_a.status_code == 200
        assert not user_a_file.exists()

        # 5. Prompt-to-Video Generation WITHOUT any uploaded video (`video_path=""`)
        assert is_create_new_video_prompt("Tạo video mới về du lịch Đà Lạt") is True
        assert is_create_new_video_prompt("Tạo 1 video 10 giây về AI") is True
        assert is_create_new_video_prompt("Cắt bỏ đoạn im lặng") is False
        assert is_create_new_video_prompt("Tạo và gắn phụ đề tiếng Việt") is False

        sb = build_storyboard_from_prompt(
            "Tạo video 8 giây về 3 mẹo học lập trình; 1. Chia nhỏ mục tiêu 2. Thực hành mỗi ngày 3. Đọc tài liệu gốc",
            target_aspect_ratio="9:16",
        )
        assert sb["theme"] == "tech"
        assert sb["target_aspect_ratio"] == "9:16"
        assert len(sb["scenes"]) == 5  # Hook + 3 main + Ending
        assert sb["scenes"][0]["role"] == "hook"
        assert sb["scenes"][-1]["role"] == "ending"

        gen_plan = client.post(
            "/api/studio/ai-edit",
            headers=hdr_a,
            json={
                "video_path": "",
                "prompt": "Tạo video giới thiệu quán cà phê hiện đại, tông màu ấm, 6 giây, 9:16",
                "target_aspect_ratio": "9:16",
                "dry_run": True,
            },
        )
        assert gen_plan.status_code == 200, gen_plan.text
        assert gen_plan.json()["status"] == "planned"
        assert gen_plan.json()["mode"] == "generate_video"
        assert len(gen_plan.json()["steps"]) >= 3

        gen_exec = client.post(
            "/api/studio/ai-edit",
            headers=hdr_a,
            json={
                "video_path": "",
                "prompt": "Tạo video giới thiệu quán cà phê hiện đại, tông màu ấm, 6 giây, 9:16",
                "target_aspect_ratio": "9:16",
                "preview": True,
                "dry_run": False,
            },
        )
        assert gen_exec.status_code == 200, gen_exec.text
        g_json = gen_exec.json()
        assert g_json["status"] == "completed"
        assert g_json["mode"] == "generate_video"
        assert g_json["is_video"] is True
        assert g_json["source_relative_path"].startswith(f"input/user_{uid_a}/")
        gen_file = Path(g_json["output_path"])
        assert gen_file.is_file()
        assert g_json["final_info"]["video"]["width"] == 540
        assert g_json["final_info"]["video"]["height"] == 960
        assert g_json["final_info"]["has_audio"] is True
        assert len(g_json["plan"]["segments"]) >= 3

        # Generated video appears in user's Media workspace & streams cleanly
        ws_res = client.get("/api/workspace/files", headers=hdr_a)
        assert ws_res.status_code == 200
        assert any(f["name"] == gen_file.name for f in ws_res.json()["input_files"])
        assert (
            client.get(
                f"/api/media/stream?path={g_json['source_relative_path']}&token={token_a}"
            ).status_code
            == 200
        )

        # Follow-up edit on the newly generated video works seamlessly
        followup = client.post(
            "/api/studio/ai-edit",
            headers=hdr_a,
            json={
                "video_path": g_json["source_relative_path"],
                "prompt": "Tăng tốc độ video lên 1.5x",
                "target_aspect_ratio": "9:16",
                "dry_run": False,
            },
        )
        assert followup.status_code == 200, followup.text
        assert followup.json()["status"] == "completed"
        assert Path(followup.json()["output_path"]).is_file()

        # Delete generated video cleanly
        del_gen = client.delete(
            f"/api/videos/file?path={g_json['source_relative_path']}", headers=hdr_a
        )
        assert del_gen.status_code == 200
        assert not gen_file.exists()

        # 6. Frontend UX hooks present
        html = client.get("/").text
        js = client.get("/static/app.js").text
        for required_id in (
            "btn-render-roughcut",
            "btn-stage-delete-video",
            "export-modal",
            "app-dialog-modal",
            "btn-pick-user-folder",
            "btn-browse-server-export-dir",
            "job-progress-bar",
            "ai-visual-mode",
            "chk-ai-voiceover",
        ):
            assert required_id in html
        for required_fn in (
            "clearMainStageVideo",
            "showConfirmModal",
            "showAlertModal",
            "openExportModal",
            "/api/export/save-local",
            "btn-del-out",
            'data.mode === "generate_video"',
        ):
            assert required_fn in js
    finally:
        app.state.db.dispose()


def test_hybrid_free_ai_video_generator_modes_and_fallbacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    import core.video_generator as vg_module
    from core.quick_editor import QuickVideoEditor
    from core.video_generator import PromptVideoGenerator, _extract_topic_title

    # Title extractor cleanly removes Vietnamese command verbs while keeping accents
    title = _extract_topic_title("Tạo video giới thiệu quán cà phê hiện đại, tông màu ấm, 12 giây, 9:16")
    assert title == "Quán cà phê hiện đại"

    # Storyboard includes English visual prompts, stock queries, and narration
    sb = build_storyboard_from_prompt(
        "Tạo video giới thiệu quán cà phê hiện đại, tông màu ấm, 8 giây, 9:16",
        target_aspect_ratio="9:16",
    )
    assert len(sb["scenes"]) >= 3
    for sc in sb["scenes"]:
        assert sc.get("visual_prompt") and "coffee" in sc["visual_prompt"].lower()
        assert sc.get("stock_query") and "coffee" in sc["stock_query"].lower()
        assert sc.get("narration")

    # 1. Offline auto mode falls back cleanly to motion_graphics
    offline_settings = Settings(ai_media_network_enabled=False, _env_file=None)
    gen_off = PromptVideoGenerator(settings=offline_settings)
    out_off = tmp_path / "offline_auto.mp4"
    res_off = gen_off.generate(
        "Tạo video giới thiệu quán cà phê hiện đại, 4 giây, 9:16",
        out_off,
        target_aspect_ratio="9:16",
        preview=True,
        visual_mode="auto",
        enable_voiceover=True,
    )
    assert out_off.is_file()
    assert res_off["visual_sources_used"]
    assert all(s == "motion_graphics" for s in res_off["visual_sources_used"])
    assert res_off["voiceover_used"] is False

    # 2. ai_image mode with mocked Pollinations free image + mocked Edge-TTS voiceover
    online_settings = Settings(ai_media_network_enabled=True, _env_file=None)

    def _fake_pollinations(_prompt: str, w: int, h: int, _seed: int, out_png: Path, _settings: Settings) -> str:
        img = Image.new("RGB", (max(320, w), max(320, h)), color=(140, 82, 48))
        out_png.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_png, format="PNG")
        return "pollinations_ai"

    def _fake_tts(_text: str, out_mp3: Path, _settings: Settings, **_kw) -> bool:
        ffmpeg = resolve_ffmpeg_bin()
        proc = subprocess.run(
            [
                ffmpeg, "-y", "-f", "lavfi",
                "-i", "sine=frequency=440:sample_rate=44100:duration=2.0",
                "-c:a", "libmp3lame",
                str(out_mp3),
            ],
            check=False,
            capture_output=True,
            timeout=30,
        )
        return proc.returncode == 0 and out_mp3.is_file()

    monkeypatch.setattr(vg_module, "fetch_hf_flux_image", lambda *_a, **_kw: None)
    monkeypatch.setattr(vg_module, "fetch_pollinations_image", _fake_pollinations)
    monkeypatch.setattr(vg_module, "synthesize_edge_tts", _fake_tts)

    gen_ai = PromptVideoGenerator(settings=online_settings)
    out_ai = tmp_path / "ai_image_tts.mp4"
    res_ai = gen_ai.generate(
        "Tạo video giới thiệu quán cà phê hiện đại, 4 giây, 9:16",
        out_ai,
        target_aspect_ratio="9:16",
        preview=True,
        visual_mode="ai_image",
        enable_voiceover=True,
    )
    assert out_ai.is_file()
    assert "pollinations_ai" in res_ai["visual_sources_used"]
    assert res_ai["voiceover_used"] is True
    qe = QuickVideoEditor()
    info_ai = qe.info(out_ai)
    assert info_ai["video"]["width"] == 540
    assert info_ai["video"]["height"] == 960
    assert info_ai["has_audio"] is True

    # 3. stock_video mode with mocked Pexels clip
    mini_stock = tmp_path / "stock_clip.mp4"
    _make_demo_mp4(mini_stock, duration=2.0)

    def _fake_pexels(_q: str, _orient: str, out_mp4: Path, _settings: Settings, **_kw) -> str:
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        out_mp4.write_bytes(mini_stock.read_bytes())
        return "pexels_stock"

    monkeypatch.setattr(vg_module, "fetch_pexels_video", _fake_pexels)
    out_stock = tmp_path / "stock_mode.mp4"
    res_stock = gen_ai.generate(
        "Tạo video giới thiệu quán cà phê hiện đại, 4 giây, 9:16",
        out_stock,
        target_aspect_ratio="9:16",
        preview=True,
        visual_mode="stock_video",
        enable_voiceover=False,
    )
    assert out_stock.is_file()
    assert "pexels_stock" in res_stock["visual_sources_used"]
    assert res_stock["voiceover_used"] is False
