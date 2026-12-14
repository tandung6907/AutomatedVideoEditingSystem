"""Tests for starter profiles, native & per-user folder picker, and async background jobs with polling."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import Settings
from core.folder_dialog import FolderDialogError
from core.media_tools import resolve_ffmpeg_bin
from core.style_learner import validate_profile_integrity


def _make_demo_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=20:duration=2.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=2.0",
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

    db_file = tmp_path / "async_folder.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    memory_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    export_root = tmp_path / "desktop_export"
    for d in (profiles_root, input_root, output_root, memory_root, assets_root, export_root):
        d.mkdir(parents=True, exist_ok=True)

    for pname in ("sample_viral_tiktok", "youtube_longform", "podcast_clip"):
        src = _PROJECT_ROOT / "profiles" / pname
        dst = profiles_root / pname
        dst.mkdir(parents=True, exist_ok=True)
        for item in src.iterdir():
            if item.is_file():
                (dst / item.name).write_bytes(item.read_bytes())

    class TestSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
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

    monkeypatch.setattr(server_module, "get_settings", lambda: TestSettings())
    return server_module.create_app(), export_root


def test_starter_profiles_and_assets_integrity() -> None:
    profiles_root = _PROJECT_ROOT / "profiles"
    for pname in ("sample_viral_tiktok", "youtube_longform", "podcast_clip"):
        res = validate_profile_integrity(profiles_root, pname)
        assert res["valid"] is True, f"Profile {pname} failed: {res}"
        assert res["missing_files"] == []

    assert (_PROJECT_ROOT / "assets" / "bgm" / "upbeat_starter_loop.wav").is_file()
    assert (_PROJECT_ROOT / "assets" / "sfx" / "whoosh_impact.wav").is_file()
    assert (_PROJECT_ROOT / "assets" / "sfx" / "soft_pop.wav").is_file()
    assert (_PROJECT_ROOT / "assets" / "broll" / "motion_grid_starter.mp4").is_file()


def test_folder_picker_browse_endpoint_and_async_jobs(tmp_path: Path, monkeypatch) -> None:
    import services.workspace_service as ws_mod

    app, export_root = _build_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # Verify Frontend exposes per-user browser folder picker & async progress UI
        html = client.get("/").text
        js = client.get("/static/app.js").text
        assert "btn-pick-user-folder" in html
        assert "btn-browse-server-export-dir" in html
        assert "job-progress-bar" in html
        assert "showDirectoryPicker" in js
        assert "/api/jobs/one-click-async" in js
        assert "/api/config/export-dir/browse" in js

        admin_token = client.post(
            "/api/auth/login", json={"identifier": "admin", "password": "Admin@123"}
        ).json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {admin_token}"}

        viewer_token = client.post(
            "/api/auth/register",
            json={
                "username": "viewer_picker",
                "email": "viewer_picker@example.com",
                "full_name": "Viewer Picker",
                "password": "Password123!",
            },
        ).json()["access_token"]
        viewer_hdr = {"Authorization": f"Bearer {viewer_token}"}

        # 1. RBAC: viewer cannot browse server export dir
        assert client.post("/api/config/export-dir/browse", headers=viewer_hdr).status_code == 403

        # 2. Admin browse: selected folder updates server export dir
        chosen_dir = tmp_path / "user_selected_exports"
        monkeypatch.setattr(ws_mod, "open_native_folder_dialog", lambda **_kw: str(chosen_dir))
        sel_res = client.post("/api/config/export-dir/browse", headers=admin_hdr)
        assert sel_res.status_code == 200
        assert sel_res.json()["status"] == "selected"
        assert sel_res.json()["cancelled"] is False
        assert Path(sel_res.json()["config"]["export_dir"]) == chosen_dir.resolve()

        # 3. Admin browse: cancelled returns cancelled=True
        monkeypatch.setattr(ws_mod, "open_native_folder_dialog", lambda **_kw: None)
        can_res = client.post("/api/config/export-dir/browse", headers=admin_hdr)
        assert can_res.status_code == 200
        assert can_res.json()["cancelled"] is True

        # 4. Admin browse: headless error returns 400 gracefully
        def _raise_headless(**_kw):
            raise FolderDialogError("Headless server")

        monkeypatch.setattr(ws_mod, "open_native_folder_dialog", _raise_headless)
        err_res = client.post("/api/config/export-dir/browse", headers=admin_hdr)
        assert err_res.status_code == 400

        # 5. Async One-Click Edit + progress polling + isolation
        demo_vid = tmp_path / "async_clip.mp4"
        _make_demo_mp4(demo_vid)
        with demo_vid.open("rb") as fh:
            up_res = client.post(
                "/api/videos/upload",
                headers=admin_hdr,
                files={"file": ("async_clip.mp4", fh, "video/mp4")},
            )
        assert up_res.status_code == 201
        rel_path = up_res.json()["relative_path"]

        q_res = client.post(
            "/api/jobs/one-click-async",
            headers=admin_hdr,
            json={
                "input_video_path": rel_path,
                "profile_name": "podcast_clip",
                "target_aspect_ratio": "9:16",
                "preview": True,
                "auto_export": True,
                "enable_asr": False,
                "use_claude": False,
                "auto_repair": True,
            },
        )
        assert q_res.status_code == 202
        job_id = q_res.json()["job_id"]

        # Another user cannot view admin's async job
        assert client.get(f"/api/jobs/{job_id}", headers=viewer_hdr).status_code == 404

        final_state = None
        for _ in range(90):
            poll = client.get(f"/api/jobs/{job_id}", headers=admin_hdr)
            assert poll.status_code == 200
            final_state = poll.json()
            if final_state["status"] in ("completed", "failed"):
                break
            time.sleep(0.25)

        assert final_state is not None
        assert final_state["status"] == "completed", final_state
        assert final_state["progress_percent"] == 100
        assert Path(final_state["exported_path"]).is_file()
        assert Path(final_state["exported_path"]).parent == chosen_dir.resolve()

        # 6. Async Batch polling
        bq = client.post(
            "/api/jobs/batch-async",
            headers=admin_hdr,
            json={
                "profile_name": "youtube_longform",
                "target_aspect_ratio": "16:9",
                "preview": True,
                "auto_export": False,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert bq.status_code == 202
        batch_job_ids = [j["job_id"] for j in bq.json()["jobs"]]
        assert len(batch_job_ids) == 1

        for _ in range(90):
            poll_b = client.get(f"/api/jobs/{batch_job_ids[0]}", headers=admin_hdr).json()
            if poll_b["status"] in ("completed", "failed"):
                assert poll_b["status"] == "completed", poll_b
                assert poll_b["progress_percent"] == 100
                break
            time.sleep(0.25)
        else:
            raise AssertionError("Batch async job did not finish in time.")
    finally:
        app.state.db.dispose()
