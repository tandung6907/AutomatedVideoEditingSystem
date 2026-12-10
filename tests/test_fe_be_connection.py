"""Automated tests for FE <-> BE connectivity, Editing Profiles, and local Auto-Export."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from api.server import create_app
from config.settings import Settings


def test_frontend_static_assets_served() -> None:
    app = create_app()
    client = TestClient(app)

    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "AI Video Editing Automation" in index_res.text
    assert "/static/app.js" in index_res.text

    js_res = client.get("/static/app.js")
    assert js_res.status_code == 200
    assert "/api/health" in js_res.text

    css_res = client.get("/static/styles.css")
    assert css_res.status_code == 200


def test_health_and_ping_endpoints() -> None:
    app = create_app()
    client = TestClient(app)

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    health = health_res.json()
    assert health["status"] == "ok"
    assert health["service"] == "video_ai_editor"
    assert health["profiles_count"] >= 1

    ping_res = client.post(
        "/api/ping",
        json={"message": "Hello Python BE", "client_time": "2026-12-10T00:00:00Z"},
    )
    assert ping_res.status_code == 200
    ping = ping_res.json()
    assert ping["backend_status"] == "connected"
    assert ping["echo"] == "Hello Python BE"
    assert "Hello Python BE" in ping["reply"]


def test_profiles_and_architecture_endpoints() -> None:
    app = create_app()
    client = TestClient(app)

    list_res = client.get("/api/profiles")
    assert list_res.status_code == 200
    profiles_data = list_res.json()
    names = [p["profile_name"] for p in profiles_data["profiles"]]
    assert "sample_viral_tiktok" in names

    detail_res = client.get("/api/profiles/sample_viral_tiktok")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["profile_name"] == "sample_viral_tiktok"
    assert detail["subtitle_rules"]["max_lines"] == 2
    assert detail["audio_rules"]["ducking"]["enabled"] is True

    missing_res = client.get("/api/profiles/non_existent_profile")
    assert missing_res.status_code == 404

    arch_res = client.get("/api/system/architecture")
    assert arch_res.status_code == 200
    arch = arch_res.json()
    assert "core" in arch["directories"]
    assert "export_manager.py" in " ".join(m["path"] for m in arch["modules"])


def test_local_auto_export_config_and_write(tmp_path: Path, monkeypatch) -> None:
    """Verify configuring a local output dir and writing a test artifact without touching real config."""
    runtime_cfg = tmp_path / "runtime_config.json"
    export_target = tmp_path / "my_pc_videos"

    class IsolatedSettings(Settings):
        @property
        def runtime_config_path(self) -> Path:
            return runtime_cfg

    import api.server as server_module

    monkeypatch.setattr(server_module, "get_settings", lambda: IsolatedSettings())

    app = server_module.create_app()
    client = TestClient(app)

    set_res = client.post(
        "/api/config/export-dir",
        json={"export_dir": str(export_target), "create_if_missing": True},
    )
    assert set_res.status_code == 200
    set_data = set_res.json()
    assert Path(set_data["export_dir"]) == export_target.resolve()
    assert set_data["exists"] is True
    assert set_data["writable"] is True
    assert set_data["source"] == "runtime_config"

    get_res = client.get("/api/config/export-dir")
    assert get_res.status_code == 200
    assert Path(get_res.json()["export_dir"]) == export_target.resolve()

    write_res = client.post("/api/export/test")
    assert write_res.status_code == 200
    write_data = write_res.json()
    saved_file = Path(write_data["saved_path"])
    assert saved_file.exists()
    assert saved_file.parent == export_target.resolve()
    assert "Auto-Export Verification" in saved_file.read_text(encoding="utf-8")
