"""Tests for Render Free lightweight cloud boot (no ML packages) and Multi-User isolation."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin


def _make_demo_mp4(path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=20:duration=2.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=2.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def _build_isolated_app(
    tmp_path: Path,
    monkeypatch,
    *,
    max_upload_size_mb: int = 100,
    auth_rate_limit_per_minute: int = 60,
):
    import api.server as server_module

    db_file = tmp_path / "multi_user.db"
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

    _max_mb = max_upload_size_mb
    _rate_limit = auth_rate_limit_per_minute

    class IsolatedSettings(Settings):
        model_config = SettingsConfigDict(
            env_file=None,
            extra="ignore",
            populate_by_name=True,
        )
        anthropic_api_key: str = ""
        max_upload_size_mb: int = _max_mb
        auth_rate_limit_per_minute: int = _rate_limit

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

    monkeypatch.setattr(
        server_module,
        "get_settings",
        lambda: IsolatedSettings(
            anthropic_api_key="",
            max_upload_size_mb=_max_mb,
            auth_rate_limit_per_minute=_rate_limit,
        ),
    )
    return server_module.create_app()


def test_lightweight_cloud_boot_without_ml_packages(tmp_path: Path) -> None:
    """Verify server boots & serves web endpoints even when CV/ML packages are absent (Render Free)."""
    db_path = (tmp_path / "cloud_boot.db").as_posix()
    script = f"""
import importlib.abc
import sys
from pathlib import Path

BLOCKED = {{"av", "cv2", "librosa", "soundfile", "scenedetect", "numpy", "imageio_ffmpeg", "faster_whisper", "torch"}}

class _Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        root = fullname.split(".")[0]
        if root in BLOCKED:
            raise ModuleNotFoundError(f"Simulated Render cloud without {{root}}")
        return None

sys.meta_path.insert(0, _Blocker())
sys.path.insert(0, r"{str(_PROJECT_ROOT)}")

import os
os.environ["DATABASE_URL"] = "sqlite:///{db_path}"
os.environ["RENDER"] = "true"

from fastapi.testclient import TestClient
from api.server import create_app

app = create_app()
client = TestClient(app)
assert client.get("/").status_code == 200
assert client.get("/api/health").status_code == 200
reg = client.post("/api/auth/register", json={{
    "username": "clouduser",
    "email": "cloud@example.com",
    "full_name": "Cloud User",
    "password": "Password123",
}})
assert reg.status_code == 201
headers = {{"Authorization": f"Bearer {{reg.json()['access_token']}}"}}
ws = client.get("/api/workspace/files", headers=headers)
assert ws.status_code == 200
assert client.get("/api/profiles", headers=headers).status_code == 200
app.state.db.dispose()
print("CLOUD_BOOT_OK")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"Cloud boot failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}"
    assert "CLOUD_BOOT_OK" in proc.stdout


def test_multi_user_strict_isolation(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # Register User A and User B, then Admin promotes both to editor
        reg_a = client.post(
            "/api/auth/register",
            json={
                "username": "alice_creator",
                "email": "alice@example.com",
                "full_name": "Alice",
                "password": "Password123",
            },
        )
        reg_b = client.post(
            "/api/auth/register",
            json={
                "username": "bob_creator",
                "email": "bob@example.com",
                "full_name": "Bob",
                "password": "Password123",
            },
        )
        assert reg_a.status_code == 201 and reg_b.status_code == 201
        uid_a = reg_a.json()["user"]["id"]
        uid_b = reg_b.json()["user"]["id"]
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        admin_login = client.post("/api/auth/login", json={"identifier": "admin", "password": "Admin@123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        assert client.patch(f"/api/admin/users/{uid_a}/role", json={"role": "editor"}, headers=admin_headers).status_code == 200
        assert client.patch(f"/api/admin/users/{uid_b}/role", json={"role": "editor"}, headers=admin_headers).status_code == 200

        # 1. Media Upload & Cross-User Access Control
        clip = tmp_path / "alice_clip.mp4"
        _make_demo_mp4(clip)
        with clip.open("rb") as fh:
            up_a = client.post(
                "/api/videos/upload",
                files={"file": ("alice_secret.mp4", fh, "video/mp4")},
                headers=headers_a,
            )
        assert up_a.status_code == 201
        alice_rel = up_a.json()["relative_path"]
        assert f"user_{uid_a}" in alice_rel

        # User B does NOT see Alice's file in workspace listing
        ws_b = client.get("/api/workspace/files", headers=headers_b).json()
        assert [f["name"] for f in ws_b["input_files"]] == []

        # User B CANNOT stream or analyze Alice's file -> 403 Forbidden
        assert client.get("/api/media/stream", params={"path": alice_rel}, headers=headers_b).status_code == 403
        assert client.post("/api/analyze", json={"video_path": alice_rel, "enable_asr": False}, headers=headers_b).status_code == 403

        # 2. Private Editing Profiles Isolation
        assert (
            client.post(
                "/api/profiles/create",
                json={"profile_name": "alice_private_style", "display_name": "Alice Style"},
                headers=headers_a,
            ).status_code
            == 201
        )
        prof_a = {p["profile_name"] for p in client.get("/api/profiles", headers=headers_a).json()["profiles"]}
        prof_b = {p["profile_name"] for p in client.get("/api/profiles", headers=headers_b).json()["profiles"]}
        assert "alice_private_style" in prof_a
        assert "sample_viral_tiktok" in prof_a
        assert "alice_private_style" not in prof_b
        assert "sample_viral_tiktok" in prof_b
        assert client.get("/api/profiles/alice_private_style", headers=headers_b).status_code == 404

        # 3. Private Persistent Memory Isolation
        assert (
            client.post(
                "/api/memory/preferences",
                json={"rule_text": "Alice private rule: warm tone", "category": "general"},
                headers=headers_a,
            ).status_code
            == 201
        )
        mem_a = client.get("/api/memory", headers=headers_a).json()["preferences"]
        mem_b = client.get("/api/memory", headers=headers_b).json()["preferences"]
        assert len(mem_a) == 1
        assert len(mem_b) == 0

        # 4. Per-User Rolling-5 Video History Isolation
        assert (
            client.post(
                "/api/videos/editing",
                json={"title": "Alice Video 1", "source_path": alice_rel},
                headers=headers_a,
            ).status_code
            == 201
        )
        for idx in range(1, 7):
            res_b = client.post(
                "/api/videos/editing",
                json={"title": f"Bob Video {idx}", "source_path": f"input/user_{uid_b}/b_{idx}.mp4"},
                headers=headers_b,
            )
            assert res_b.status_code == 201

        hist_a = client.get("/api/videos/editing", headers=headers_a).json()
        hist_b = client.get("/api/videos/editing", headers=headers_b).json()
        assert [v["title"] for v in hist_a["videos"]] == ["Alice Video 1"]
        assert hist_b["count"] == 5
        assert "Alice Video 1" not in [v["title"] for v in hist_b["videos"]]
    finally:
        app.state.db.dispose()


def test_upload_size_limit_rate_limit_and_security_headers(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(
        tmp_path,
        monkeypatch,
        max_upload_size_mb=1,
        auth_rate_limit_per_minute=4,
    )
    try:
        client = TestClient(app)

        # Security headers verified on responses
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers.get("X-Content-Type-Options") == "nosniff"
        assert health.headers.get("X-Frame-Options") == "DENY"

        # Register 1 user, then login Admin and test upload > 1MB -> 413
        admin_login = client.post("/api/auth/login", json={"identifier": "admin", "password": "Admin@123"})
        assert admin_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        oversized_bytes = b"0" * (1024 * 1024 + 128)
        up_res = client.post(
            "/api/videos/upload",
            files={"file": ("too_big.mp4", oversized_bytes, "video/mp4")},
            headers=admin_headers,
        )
        assert up_res.status_code == 413

        # Auth rate limit (4/min): remaining 3 login calls succeed/fail normally, 5th hits 429
        for _ in range(3):
            client.post("/api/auth/login", json={"identifier": "admin", "password": "wrong"})
        rate_limited = client.post("/api/auth/login", json={"identifier": "admin", "password": "wrong"})
        assert rate_limited.status_code == 429
    finally:
        app.state.db.dispose()
