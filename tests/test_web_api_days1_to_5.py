"""End-to-End Web API Integration Tests covering Days 1 to 5 (FE <-> BE)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin
from core.video_analyzer import VideoAnalyzer


def _make_demo_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "testsrc=size=480x270:rate=24:duration=3.0",
            "-f", "lavfi", "-i", "sine=frequency=520:sample_rate=16000:duration=3.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def _build_isolated_app(tmp_path: Path, monkeypatch):
    import api.server as server_module

    db_file = tmp_path / "web_e2e.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    memory_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    for d in (profiles_root, input_root, output_root, memory_root, assets_root):
        d.mkdir(parents=True, exist_ok=True)

    real_sample = _PROJECT_ROOT / "profiles" / "sample_viral_tiktok"
    if real_sample.is_dir():
        target_sample = profiles_root / "sample_viral_tiktok"
        target_sample.mkdir(parents=True, exist_ok=True)
        for item in real_sample.iterdir():
            if item.is_file():
                (target_sample / item.name).write_bytes(item.read_bytes())

    class IsolatedSettings(Settings):
        anthropic_api_key: str = ""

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


def test_modular_packages_imports() -> None:
    """Verify per-domain schemas, services, and routers packages import cleanly."""
    import routers.admin
    import routers.auth
    import routers.pages
    import routers.profiles
    import routers.studio
    import routers.workspace
    import schemas.analysis
    import schemas.auth
    import schemas.editing
    import schemas.export
    import schemas.memory
    import schemas.profile
    import schemas.quality
    import schemas.video
    import services.auth_service
    import services.memory_service
    import services.profile_service
    import services.studio_service
    import services.video_history_service
    import services.workspace_service

    assert hasattr(schemas.profile, "EditingProfile")
    assert hasattr(schemas.analysis, "VideoAnalysisResult")
    assert hasattr(schemas.editing, "EditingPlan")
    assert hasattr(schemas.quality, "QualityReport")
    assert hasattr(services.studio_service, "StudioService")
    assert hasattr(routers.studio, "router")


def test_web_e2e_days_1_to_5_pipeline_and_rbac(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # 1. Verify CapCut/Canva minimalist UI elements & removal of old FE-BE diagnostic clutter
        html = client.get("/").text
        assert "VideoAI Studio" in html
        assert "studio-video-player" in html
        assert "timeline-track-segments" in html
        assert "btn-studio-analyze" in html
        assert "btn-render-roughcut" in html
        assert "Kiểm thử Ping JS" not in html
        assert "Telemetry Python Backend" not in html

        js = client.get("/static/app.js").text
        assert "/api/analyze" in js
        assert "/api/profiles/learn" in js
        assert "/api/plan/create" in js
        assert "/api/editor/rough-cut" in js
        assert "/api/media/stream" in js

        # 2. Viewer RBAC enforcement on new Studio AI endpoints
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "studio_viewer",
                "email": "sv@example.com",
                "full_name": "Studio Viewer",
                "password": "Password123",
            },
        )
        assert reg.status_code == 201
        viewer_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        assert client.post("/api/analyze", json={"video_path": "x.mp4"}, headers=viewer_headers).status_code == 403
        assert (
            client.post(
                "/api/profiles/learn",
                json={"profile_name": "v_p", "sample_video_path": "x.mp4"},
                headers=viewer_headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/memory/preferences",
                json={"rule_text": "No zoom"},
                headers=viewer_headers,
            ).status_code
            == 403
        )

        # 3. Login Admin and configure Local PC Auto-Export dir
        admin_login = client.post(
            "/api/auth/login",
            json={"identifier": "admin", "password": "Admin@123"},
        )
        assert admin_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        pc_export_dir = tmp_path / "pc_final_exports"
        cfg_res = client.post(
            "/api/config/export-dir",
            json={"export_dir": str(pc_export_dir), "create_if_missing": True},
            headers=admin_headers,
        )
        assert cfg_res.status_code == 200

        ws_res = client.get("/api/workspace/files", headers=admin_headers)
        assert ws_res.status_code == 200
        assert ws_res.json()["ffmpeg_available"] is True

        arch_res = client.get("/api/system/architecture", headers=admin_headers)
        assert arch_res.status_code == 200
        ready_paths = {m["path"] for m in arch_res.json()["modules"] if m["status"] == "ready"}
        assert {
            "schemas/",
            "services/",
            "routers/",
            "core/video_analyzer.py",
            "core/style_learner.py",
            "memory/memory_store.py",
            "core/editing_planner.py",
            "core/video_editor.py",
        }.issubset(ready_paths)

        # 4. Upload synthetic video into input/
        sample_src = tmp_path / "raw_sample.mp4"
        _make_demo_mp4(sample_src)
        with sample_src.open("rb") as fh:
            up_res = client.post(
                "/api/videos/upload",
                files={"file": ("demo_input.mp4", fh, "video/mp4")},
                headers=admin_headers,
            )
        assert up_res.status_code == 201
        uploaded_rel = up_res.json()["relative_path"]

        # 5. Run Video Analysis (Days 2-3)
        an_res = client.post(
            "/api/analyze",
            json={"video_path": uploaded_rel, "enable_asr": False, "save_report": True},
            headers=admin_headers,
        )
        assert an_res.status_code == 200
        an_data = an_res.json()
        assert an_data["metadata"]["width"] == 480
        assert an_data["editing"]["total_scenes"] >= 1
        assert an_data["audio"]["has_audio"] is True

        # 6. Run One-Time Style Learning (Day 4) & check Integrity + YAML
        learn_res = client.post(
            "/api/profiles/learn",
            json={
                "profile_name": "web_learned_style",
                "display_name": "Web Learned Style",
                "sample_video_path": uploaded_rel,
                "enable_asr": False,
                "use_claude": False,
            },
            headers=admin_headers,
        )
        assert learn_res.status_code == 201
        assert learn_res.json()["integrity"]["valid"] is True

        yaml_res = client.get("/api/profiles/web_learned_style/yaml", headers=admin_headers)
        assert yaml_res.status_code == 200
        assert "profile_name: web_learned_style" in yaml_res.json()["yaml"]

        # 7. Save Persistent Memory rule
        mem_res = client.post(
            "/api/memory/preferences",
            json={"rule_text": "Giữ padding 90ms tự nhiên", "category": "pacing"},
            headers=admin_headers,
        )
        assert mem_res.status_code == 201
        mem_list = client.get("/api/memory", headers=admin_headers)
        assert mem_list.status_code == 200
        assert len(mem_list.json()["preferences"]) == 1

        # 8. Create EditingPlan (Day 5) & Render Rough-Cut 9:16 + Auto-Export
        plan_res = client.post(
            "/api/plan/create",
            json={
                "input_video_path": uploaded_rel,
                "profile_name": "web_learned_style",
                "target_aspect_ratio": "9:16",
                "enable_asr": False,
                "use_claude": False,
            },
            headers=admin_headers,
        )
        assert plan_res.status_code == 200
        plan = plan_res.json()["plan"]
        assert len(plan["segments"]) >= 1

        render_res = client.post(
            "/api/editor/rough-cut",
            json={"plan": plan, "preview": True, "auto_export": True},
            headers=admin_headers,
        )
        assert render_res.status_code == 200
        render_data = render_res.json()
        assert render_data["status"] == "rendered"
        assert render_data["aspect_ratio"] == "9:16"
        assert (render_data["width"], render_data["height"]) == (540, 960)
        exported_path = Path(render_data["exported_path"])
        assert exported_path.exists()
        assert exported_path.parent.resolve() == pc_export_dir.resolve()

        # Probe final exported file directly
        out_meta = VideoAnalyzer().probe_metadata(exported_path)
        assert (out_meta.width, out_meta.height) == (540, 960)
        assert out_meta.has_audio is True

        # Exported video recorded in SQLite DB rolling history
        hist_res = client.get("/api/videos/exported", headers=admin_headers)
        assert hist_res.status_code == 200
        assert any(v["filename"] == exported_path.name for v in hist_res.json()["videos"])

        # 9. Media streaming endpoint security & playback verification
        assert client.get(f"/api/media/stream?path={uploaded_rel}").status_code == 401
        assert (
            client.get("/api/media/stream", params={"path": "../.env"}, headers=admin_headers).status_code
            in (403, 404)
        )
        stream_src = client.get(
            "/api/media/stream",
            params={"path": uploaded_rel, "token": admin_login.json()["access_token"]},
        )
        assert stream_src.status_code == 200
        assert stream_src.headers["content-type"].startswith("video/")
        assert len(stream_src.content) > 1000

        stream_out = client.get(
            "/api/media/stream",
            params={"path": str(exported_path)},
            headers=admin_headers,
        )
        assert stream_out.status_code == 200
        assert len(stream_out.content) > 1000
    finally:
        app.state.db.dispose()
