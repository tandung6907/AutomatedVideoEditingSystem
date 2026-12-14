"""Web API & Multi-User Isolation tests for Days 6-10 endpoints (Render, One-Click, QC, Batch Jobs, Rollback)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin


def _make_demo_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=20:duration=2.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=2.5",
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
        timeout=30,
    )
    assert proc.returncode == 0


def _build_app(tmp_path: Path, monkeypatch):
    import api.server as server_module

    db_file = tmp_path / "web_d6_10.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    memory_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    export_root = tmp_path / "desktop_export"
    for d in (profiles_root, input_root, output_root, memory_root, assets_root, export_root):
        d.mkdir(parents=True, exist_ok=True)

    real_sample = _PROJECT_ROOT / "profiles" / "sample_viral_tiktok"
    target_sample = profiles_root / "sample_viral_tiktok"
    target_sample.mkdir(parents=True, exist_ok=True)
    for item in real_sample.iterdir():
        if item.is_file():
            (target_sample / item.name).write_bytes(item.read_bytes())

    class TestSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
        anthropic_api_key: str = ""
        auto_export_dir: str = str(export_root)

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

    monkeypatch.setattr(server_module, "get_settings", lambda: TestSettings())
    return server_module.create_app(), export_root


def _login_admin(client: TestClient) -> str:
    res = client.post("/api/auth/login", json={"identifier": "admin", "password": "Admin@123"})
    assert res.status_code == 200
    return res.json()["access_token"]


def _register_user(client: TestClient, username: str) -> tuple[str, int]:
    res = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "full_name": username,
            "password": "Password123!",
        },
    )
    assert res.status_code == 201
    return res.json()["access_token"], res.json()["user"]["id"]


def test_full_render_one_click_qc_batch_and_rollback_endpoints(tmp_path: Path, monkeypatch) -> None:
    app, export_root = _build_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        admin_token = _login_admin(client)
        admin_hdr = {"Authorization": f"Bearer {admin_token}"}
        cfg_res = client.post(
            "/api/config/export-dir",
            headers=admin_hdr,
            json={"export_dir": str(export_root), "create_if_missing": True},
        )
        assert cfg_res.status_code == 200

        viewer_token, _ = _register_user(client, "viewer_d9")
        viewer_hdr = {"Authorization": f"Bearer {viewer_token}"}

        demo_vid = tmp_path / "upload_clip.mp4"
        _make_demo_mp4(demo_vid)
        with demo_vid.open("rb") as fh:
            up_res = client.post(
                "/api/videos/upload",
                headers=admin_hdr,
                files={"file": ("upload_clip.mp4", fh, "video/mp4")},
            )
        assert up_res.status_code == 201
        rel_path = up_res.json()["relative_path"]

        # Viewer must be denied edit/render/batch
        assert (
            client.post(
                "/api/editor/one-click",
                headers=viewer_hdr,
                json={"input_video_path": rel_path},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/jobs/batch",
                headers=viewer_hdr,
                json={"profile_name": "sample_viral_tiktok"},
            ).status_code
            == 403
        )

        # Admin One-Click Edit -> Plan + Full Render + 8-point QC + Auto-Export
        oc_res = client.post(
            "/api/editor/one-click",
            headers=admin_hdr,
            json={
                "input_video_path": rel_path,
                "profile_name": "sample_viral_tiktok",
                "target_aspect_ratio": "9:16",
                "preview": True,
                "auto_export": True,
                "enable_asr": False,
                "use_claude": False,
                "auto_repair": True,
            },
        )
        assert oc_res.status_code == 200, oc_res.text
        oc_data = oc_res.json()
        assert oc_data["status"] == "completed"
        render_info = oc_data["render"]
        assert render_info["qc_passed"] is True
        assert render_info["qc_score"] == 100.0
        assert Path(render_info["exported_path"]).is_file()
        assert Path(render_info["qc_report_path"]).is_file()
        assert Path(render_info["exported_path"]).parent == export_root.resolve()

        # Manual QC inspect endpoint
        qc_res = client.post(
            "/api/qc/inspect",
            headers=admin_hdr,
            json={
                "video_path": render_info["output_path"],
                "plan": oc_data["plan"],
                "preview": True,
            },
        )
        assert qc_res.status_code == 200
        assert len(qc_res.json()["checks"]) == 8

        # Batch jobs & isolation check (viewer cannot see admin's job!)
        batch_res = client.post(
            "/api/jobs/batch",
            headers=admin_hdr,
            json={
                "profile_name": "sample_viral_tiktok",
                "target_aspect_ratio": "16:9",
                "preview": True,
                "auto_export": True,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert batch_res.status_code == 200
        batch_data = batch_res.json()
        assert batch_data["total_videos"] == 1
        assert batch_data["succeeded"] == 1
        job_id = batch_data["jobs"][0]["job_id"]

        assert client.get(f"/api/jobs/{job_id}", headers=admin_hdr).status_code == 200
        assert client.get(f"/api/jobs/{job_id}", headers=viewer_hdr).status_code == 404

        # Profile learn twice (overwrite=True creates backup) -> list backups & rollback
        learn1 = client.post(
            "/api/profiles/learn",
            headers=admin_hdr,
            json={
                "profile_name": "my_brand_style",
                "display_name": "V1 Style",
                "sample_video_path": rel_path,
                "overwrite": False,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert learn1.status_code == 201
        learn2 = client.post(
            "/api/profiles/learn",
            headers=admin_hdr,
            json={
                "profile_name": "my_brand_style",
                "display_name": "V2 Style",
                "sample_video_path": rel_path,
                "overwrite": True,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert learn2.status_code == 201

        backups_res = client.get("/api/profiles/my_brand_style/backups", headers=admin_hdr)
        assert backups_res.status_code == 200
        backups = backups_res.json()["backups"]
        assert len(backups) >= 1

        rb_res = client.post(
            "/api/profiles/my_brand_style/rollback",
            headers=admin_hdr,
            json={"backup_name": backups[0]},
        )
        assert rb_res.status_code == 200
        assert rb_res.json()["profile"]["display_name"] == "V1 Style"
    finally:
        app.state.db.dispose()
