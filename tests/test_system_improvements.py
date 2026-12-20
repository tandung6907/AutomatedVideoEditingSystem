"""Verification tests for system-wide reliability, security, caching, and architecture improvements."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from config.settings import Settings, get_settings
from core.job_manager import JobManager
from core.rate_limiter import RateLimiter
from core.storage import StorageService
from services import AIAssistantService, StudioService


def _build_test_app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test_imp.db').as_posix()}")
    monkeypatch.setenv("AUTO_EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-improvements-2026-x9")
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "false")
    monkeypatch.setenv("QUOTA_DAILY_JOBS", "1")
    get_settings.cache_clear()

    import api.server as server_mod

    app = server_mod.create_app()
    return app


def test_jwt_logout_revocation_and_token_version(tmp_path: Path, monkeypatch) -> None:
    app = _build_test_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "revoketest",
                "email": "revoketest@example.com",
                "full_name": "Revoke Test",
                "password": "Password123!",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        hdr = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/auth/me", headers=hdr).status_code == 200

        out = client.post("/api/auth/logout", headers=hdr)
        assert out.status_code == 200
        assert out.json()["status"] == "logged_out"

        # Old JWT must be rejected immediately after logout
        after = client.get("/api/auth/me", headers=hdr)
        assert after.status_code == 401

        # New login issues a fresh token with incremented token_version
        login = client.post(
            "/api/auth/login",
            json={"identifier": "revoketest", "password": "Password123!"},
        )
        assert login.status_code == 200
        new_hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=new_hdr).status_code == 200


def test_rate_limiter_eviction_and_bounded_keys() -> None:
    rl = RateLimiter(max_keys=120)
    for i in range(150):
        rl.check(f"ip:{i}", limit=10, window_sec=60)
    assert len(rl._buckets) <= 120


def test_analysis_cache_invalidates_on_content_change(tmp_path: Path, monkeypatch) -> None:
    app = _build_test_app(tmp_path, monkeypatch)
    ctx = app.state.ctx
    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "cacheuser",
                "email": "cacheuser@example.com",
                "full_name": "Cache User",
                "password": "Password123!",
            },
        )
        user_id = reg.json()["user"]["id"]
        user = ctx.auth_service.get_user_by_id(user_id)

        video_file = tmp_path / "clip.mp4"
        video_file.write_bytes(b"AAAA-original-video-bytes-123456")

        analyses_dir = ctx.workspace_service.user_memory_dir(user) / "analyses"
        analyses_dir.mkdir(parents=True, exist_ok=True)
        fp = StudioService._compute_file_fingerprint(video_file)
        cache_file = analyses_dir / "clip__analysis_20260101_000000.json"
        cache_file.write_text(
            json.dumps({"video_path": str(video_file), "file_fingerprint": fp, "ok": True}),
            encoding="utf-8",
        )

        # Unchanged file hits cache
        hit = ctx.studio_service.find_cached_analysis(video_file, user)
        assert hit is not None and hit["ok"] is True

        # Overwriting same filename with new bytes invalidates stale cache
        video_file.write_bytes(b"BBBB-brand-new-video-content-different-size-9999999")
        miss = ctx.studio_service.find_cached_analysis(video_file, user)
        assert miss is None


def test_job_cancel_endpoint_and_async_sse_headers(tmp_path: Path, monkeypatch) -> None:
    app = _build_test_app(tmp_path, monkeypatch)
    ctx = app.state.ctx
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"identifier": "admin", "password": "Admin@123"},
        )
        assert login.status_code == 200
        hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
        admin_user = ctx.auth_service.get_user_by_id(login.json()["user"]["id"])

        mgr = ctx.job_service.manager_for_user(admin_user)
        dummy_video = tmp_path / "dummy.mp4"
        dummy_video.write_bytes(b"0000")
        cp = mgr.create_job(
            input_video_path=dummy_video,
            profile_name="sample_viral_tiktok",
            target_aspect_ratio="9:16",
        )
        assert cp.status == "pending"
        assert cp.stage_timings_sec == {}

        # Cancel pending job via API
        cancel_res = client.post(f"/api/jobs/{cp.job_id}/cancel", headers=hdr)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"

        # SSE stream terminates cleanly on cancelled job with anti-buffering headers
        sse_res = client.get(f"/api/jobs/{cp.job_id}/events", headers=hdr)
        assert sse_res.status_code == 200
        assert "text/event-stream" in sse_res.headers.get("content-type", "")
        assert sse_res.headers.get("x-accel-buffering") == "no"
        assert '"status": "cancelled"' in sse_res.text


def test_ai_assistant_modularization_frontend_utils_and_defaults(tmp_path: Path, monkeypatch) -> None:
    app = _build_test_app(tmp_path, monkeypatch)
    ctx = app.state.ctx
    assert isinstance(ctx.studio_service.ai_assistant, AIAssistantService)
    assert ctx.settings.claude_model != "claude-sonnet-5-5"
    assert ctx.settings.job_max_workers >= 1

    # Storage download_file no-op in local mode
    storage = StorageService(settings=Settings())
    target = tmp_path / "local.mp4"
    assert storage.download_file("inputs/local.mp4", target) == target

    # Docker compose mounts shared volumes between web and worker
    compose_text = (Path(__file__).resolve().parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
    for vol in ("media_input", "media_output", "media_memory", "media_data"):
        assert vol in compose_text

    # Frontend modular utils served properly
    with TestClient(app) as client:
        res = client.get("/static/modules/utils.js")
        assert res.status_code == 200
        assert "FramemintUtils" in res.text
        html = client.get("/").text
        assert "/static/modules/utils.js" in html
