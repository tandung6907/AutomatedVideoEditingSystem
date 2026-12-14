"""E2E & Integration Tests for Production SaaS features, Real Email Verification, and Framemint UI."""
# ruff: noqa: E402

from __future__ import annotations

import json
import logging
import os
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
from core.email_service import verify_email_domain_mx
from core.logging_config import JsonLogFormatter
from core.media_tools import resolve_ffmpeg_bin
from core.retention import purge_expired_media
from core.storage import StorageService


def _make_demo_mp4(path: Path, duration_sec: float = 2.0) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=15:duration={duration_sec}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=16000:duration={duration_sec}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def _build_saas_app(tmp_path: Path, monkeypatch, **overrides):
    import api.server as server_module

    db_file = tmp_path / "saas_e2e.db"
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

    defaults = {
        "anthropic_api_key": "",
        "require_email_verification": False,
        "email_check_mx": False,
        "email_provider": "log",
        "quota_daily_jobs": 20,
        "quota_monthly_minutes": 120,
        "max_concurrent_jobs_per_user": 2,
        "max_video_duration_sec": 1800,
        "storage_backend": "local",
        "media_retention_days": 14,
        "log_format": "text",
        "auth_rate_limit_per_minute": 100,
    }
    defaults.update(overrides)

    class IsolatedSaasSettings(Settings):
        model_config = SettingsConfigDict(
            env_file=None,
            extra="ignore",
            populate_by_name=True,
        )

        anthropic_api_key: str = defaults["anthropic_api_key"]
        require_email_verification: bool = defaults["require_email_verification"]
        email_check_mx: bool = defaults["email_check_mx"]
        email_provider: str = defaults["email_provider"]
        quota_daily_jobs: int = defaults["quota_daily_jobs"]
        quota_monthly_minutes: int = defaults["quota_monthly_minutes"]
        max_concurrent_jobs_per_user: int = defaults["max_concurrent_jobs_per_user"]
        max_video_duration_sec: int = defaults["max_video_duration_sec"]
        storage_backend: str = defaults["storage_backend"]
        media_retention_days: int = defaults["media_retention_days"]
        log_format: str = defaults["log_format"]
        auth_rate_limit_per_minute: int = defaults["auth_rate_limit_per_minute"]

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
        lambda: IsolatedSaasSettings(**defaults),
    )
    return server_module.create_app(), IsolatedSaasSettings


def _promote_to_editor(client: TestClient, user_id: int) -> None:
    admin_login = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "Admin@123"},
    )
    assert admin_login.status_code == 200, admin_login.text
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    promoted = client.patch(
        f"/api/admin/users/{user_id}/role",
        json={"role": "editor"},
        headers=admin_headers,
    )
    assert promoted.status_code == 200, promoted.text


def test_real_email_verification_mx_disposable_otp_and_terms(tmp_path: Path, monkeypatch) -> None:
    import core.email_service as email_mod
    import services.auth_service as auth_svc_mod

    def _fake_mx(email: str) -> tuple[bool, str]:
        ok = email.endswith("@gmail.com")
        return ok, "" if ok else "Tên miền email không có máy chủ MX"

    # Mock MX check deterministically (no real DNS lookup required in CI/offline)
    monkeypatch.setattr(email_mod, "verify_email_domain_mx", _fake_mx)
    monkeypatch.setattr(auth_svc_mod, "verify_email_domain_mx", _fake_mx)

    app, _ = _build_saas_app(
        tmp_path,
        monkeypatch,
        require_email_verification=True,
        email_check_mx=True,
        email_provider="log",
    )
    try:
        client = TestClient(app)

        # 1. Terms must be accepted
        resp = client.post(
            "/api/auth/register",
            json={
                "username": "alice_v",
                "email": "alice@gmail.com",
                "full_name": "Alice",
                "password": "Password123!",
                "terms_accepted": False,
            },
        )
        assert resp.status_code == 400

        # 2. Disposable email blocked
        resp = client.post(
            "/api/auth/register",
            json={
                "username": "alice_disp",
                "email": "alice@mailinator.com",
                "full_name": "Alice",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert resp.status_code == 400

        # 3. Domain failing MX check blocked
        resp = client.post(
            "/api/auth/register",
            json={
                "username": "alice_nomx",
                "email": "alice@nonexistent-domain-xyz123.com",
                "full_name": "Alice",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert resp.status_code == 400

        # 4. Valid registration creates unverified account and dispatches OTP
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "alice_real",
                "email": "alice@gmail.com",
                "full_name": "Alice Real",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert reg.status_code == 201
        reg_data = reg.json()
        assert reg_data["email_verification_required"] is True
        assert reg_data["access_token"] == ""
        assert len(app.state.ctx.email_service.outbox) == 1
        first_otp = app.state.ctx.email_service.outbox[-1]["otp_code"]

        # 5. Login blocked with 403 until OTP verified
        login_blocked = client.post(
            "/api/auth/login",
            json={"identifier": "alice_real", "password": "Password123!"},
        )
        assert login_blocked.status_code == 403

        # 6. Resend OTP produces a fresh code
        resend = client.post(
            "/api/auth/resend-verification",
            json={"email": "alice@gmail.com"},
        )
        assert resend.status_code == 200
        assert len(app.state.ctx.email_service.outbox) == 2
        latest_otp = app.state.ctx.email_service.outbox[-1]["otp_code"]
        assert len(first_otp) == 6 and len(latest_otp) == 6

        # 7. Wrong OTP rejected
        bad_verify = client.post(
            "/api/auth/verify-email",
            json={"email": "alice@gmail.com", "code": "000000" if latest_otp != "000000" else "999999"},
        )
        assert bad_verify.status_code == 400

        # 8. Correct OTP verifies user and returns JWT
        ok_verify = client.post(
            "/api/auth/verify-email",
            json={"email": "alice@gmail.com", "code": latest_otp},
        )
        assert ok_verify.status_code == 200
        verify_data = ok_verify.json()
        assert verify_data["access_token"]
        assert verify_data["user"]["email_verified"] is True

        # 9. Login succeeds afterwards
        login_ok = client.post(
            "/api/auth/login",
            json={"identifier": "alice_real", "password": "Password123!"},
        )
        assert login_ok.status_code == 200

        # 10. Legal terms endpoint exposes Framemint copyright clauses
        terms = client.get("/api/legal/terms")
        assert terms.status_code == 200
        assert terms.json()["brand"] == "Framemint"
    finally:
        app.state.ctx.db.engine.dispose()


def test_real_mx_syntax_validation_unit() -> None:
    ok_bad, _ = verify_email_domain_mx("invalid-email-without-at")
    assert ok_bad is False


def test_upload_magic_bytes_duration_delete_and_account_wipe(tmp_path: Path, monkeypatch) -> None:
    app, _ = _build_saas_app(tmp_path, monkeypatch, max_video_duration_sec=2)
    try:
        client = TestClient(app)

        reg_a = client.post(
            "/api/auth/register",
            json={
                "username": "user_upload_a",
                "email": "up_a@example.com",
                "full_name": "Upload A",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert reg_a.status_code == 201
        _promote_to_editor(client, reg_a.json()["user"]["id"])
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

        reg_b = client.post(
            "/api/auth/register",
            json={
                "username": "user_upload_b",
                "email": "up_b@example.com",
                "full_name": "Upload B",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert reg_b.status_code == 201
        _promote_to_editor(client, reg_b.json()["user"]["id"])
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # 1. Spoofed .mp4 containing plain text -> rejected 400 by magic-byte validator
        spoof = client.post(
            "/api/videos/upload",
            headers=headers_a,
            files={"file": ("fake.mp4", b"<html>not a real video</html>", "video/mp4")},
        )
        assert spoof.status_code == 400

        # 2. Valid MP4 exceeding max_video_duration_sec=2 (4.0s) -> rejected 400
        long_mp4 = tmp_path / "long.mp4"
        _make_demo_mp4(long_mp4, duration_sec=4.0)
        too_long = client.post(
            "/api/videos/upload",
            headers=headers_a,
            files={"file": ("long.mp4", long_mp4.read_bytes(), "video/mp4")},
        )
        assert too_long.status_code == 400

        # 3. Valid MP4 within limit (1.5s) -> accepted 201
        short_mp4 = tmp_path / "short.mp4"
        _make_demo_mp4(short_mp4, duration_sec=1.5)
        uploaded = client.post(
            "/api/videos/upload",
            headers=headers_a,
            files={"file": ("short.mp4", short_mp4.read_bytes(), "video/mp4")},
        )
        assert uploaded.status_code == 201
        rel_path = uploaded.json()["path"]

        # 4. User B cannot delete User A's file (403)
        forbidden_del = client.delete(f"/api/videos/file?path={rel_path}", headers=headers_b)
        assert forbidden_del.status_code == 403

        # 5. User A can delete their own uploaded file
        ok_del = client.delete(f"/api/videos/file?path={rel_path}", headers=headers_a)
        assert ok_del.status_code == 200
        assert ok_del.json()["status"] == "deleted"
        assert ok_del.json()["filename"] == "short.mp4"

        # 6. Upload another file then wipe entire account data
        uploaded2 = client.post(
            "/api/videos/upload",
            headers=headers_a,
            files={"file": ("short2.mp4", short_mp4.read_bytes(), "video/mp4")},
        )
        assert uploaded2.status_code == 201
        wipe = client.delete("/api/account/data", headers=headers_a)
        assert wipe.status_code == 200
        assert wipe.json()["status"] == "wiped"
        assert wipe.json()["cleared_directories"] >= 1
    finally:
        app.state.ctx.db.engine.dispose()


def test_quota_cost_estimator_sse_storage_retention_logging_and_backup(
    tmp_path: Path, monkeypatch
) -> None:
    app, settings_cls = _build_saas_app(
        tmp_path,
        monkeypatch,
        quota_daily_jobs=1,
        quota_monthly_minutes=10,
        max_concurrent_jobs_per_user=1,
    )
    try:
        client = TestClient(app)
        reg = client.post(
            "/api/auth/register",
            json={
                "username": "quota_user",
                "email": "quota@example.com",
                "full_name": "Quota User",
                "password": "Password123!",
                "terms_accepted": True,
            },
        )
        assert reg.status_code == 201
        _promote_to_editor(client, reg.json()["user"]["id"])
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Upload sample video
        clip = tmp_path / "sample.mp4"
        _make_demo_mp4(clip, duration_sec=2.0)
        up = client.post(
            "/api/videos/upload",
            headers=headers,
            files={"file": ("sample.mp4", clip.read_bytes(), "video/mp4")},
        )
        assert up.status_code == 201
        video_path = up.json()["path"]

        # 1. Quota endpoint shows limits
        q0 = client.get("/api/account/quota", headers=headers)
        assert q0.status_code == 200
        assert q0.json()["daily_jobs_limit"] == 1
        assert q0.json()["daily_jobs_used"] == 0

        # 2. Cost estimator endpoint
        est = client.post(
            "/api/editor/estimate-cost",
            headers=headers,
            json={"video_path": video_path, "duration_sec": 30, "preview": True},
        )
        assert est.status_code == 200
        est_body = est.json()
        assert est_body["total_estimated_usd"] >= 0
        assert "breakdown_usd" in est_body

        # 3. Start async job -> wait until finished -> stream SSE events -> verify 2nd job hits daily quota (429)
        job_resp = client.post(
            "/api/jobs/one-click-async",
            headers=headers,
            json={
                "input_video_path": video_path,
                "profile_name": "sample_viral_tiktok",
                "preview": True,
                "auto_export": False,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert job_resp.status_code == 202
        job_id = job_resp.json()["job_id"]

        for _ in range(40):
            poll = client.get(f"/api/jobs/{job_id}", headers=headers)
            if poll.json()["status"] in ("completed", "failed"):
                break
            time.sleep(0.25)

        sse = client.get(f"/api/jobs/{job_id}/events", headers=headers)
        assert sse.status_code == 200
        assert "text/event-stream" in sse.headers["content-type"]
        assert "data: {" in sse.text
        assert "progress_percent" in sse.text

        # Second job exceeds quota_daily_jobs=1 -> 429 QuotaExceededError
        job_resp_2 = client.post(
            "/api/jobs/one-click-async",
            headers=headers,
            json={
                "input_video_path": video_path,
                "profile_name": "sample_viral_tiktok",
                "auto_export": False,
                "enable_asr": False,
                "use_claude": False,
            },
        )
        assert job_resp_2.status_code == 429

        # 4. Storage presign API (local fallback + mocked S3 client)
        presign_up = client.post(
            "/api/storage/presign-upload",
            headers=headers,
            json={"filename": "demo.mp4", "content_type": "video/mp4"},
        )
        assert presign_up.status_code == 200
        assert presign_up.json()["backend"] == "local"

        presign_dl = client.get(
            f"/api/storage/presign-download?object_key={video_path}",
            headers=headers,
        )
        assert presign_dl.status_code == 200
        assert "/api/media/stream" in presign_dl.json()["download_url"]

        class _FakeS3:
            def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
                return f"https://r2.example.com/{Params['Bucket']}/{Params['Key']}?method={ClientMethod}"

        s3_settings = settings_cls(storage_backend="s3", s3_bucket="framemint-media")
        s3_storage = StorageService(settings=s3_settings, s3_client=_FakeS3())
        assert s3_storage.is_s3_enabled is True
        s3_up = s3_storage.generate_presigned_upload_url("users/1/demo.mp4")
        assert s3_up["backend"] == "s3"
        assert "https://r2.example.com/framemint-media/" in s3_up["upload_url"]

        # 5. Media retention cleanup removes expired & .tmp files, keeps .gitkeep & fresh files
        ret_dir = tmp_path / "retention_test"
        ret_dir.mkdir(parents=True, exist_ok=True)
        (ret_dir / ".gitkeep").write_text("", encoding="utf-8")
        (ret_dir / ".chunk.tmp").write_bytes(b"tmp")
        old_file = ret_dir / "old.mp4"
        old_file.write_bytes(b"old")
        now_ts = time.time()
        old_mtime = now_ts - 20 * 86400

        os.utime(old_file, (old_mtime, old_mtime))
        fresh_file = ret_dir / "fresh.mp4"
        fresh_file.write_bytes(b"fresh")

        res = purge_expired_media([ret_dir], max_age_days=14, now_ts=now_ts)
        assert res["deleted_count"] == 2
        assert (ret_dir / ".gitkeep").is_file()
        assert fresh_file.is_file()
        assert not old_file.exists()

        # 6. Structured JSON logging formatter
        formatter = JsonLogFormatter()
        record = logging.LogRecord(
            name="framemint.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Job %s completed",
            args=("job_1",),
            exc_info=None,
        )
        parsed_log = json.loads(formatter.format(record))
        assert parsed_log["level"] == "INFO"
        assert parsed_log["message"] == "Job job_1 completed"

        # 7. DB backup utility
        import scripts.backup_db as backup_mod

        monkeypatch.setattr(backup_mod, "get_settings", lambda: settings_cls())
        backup_file = backup_mod.backup_database(tmp_path / "backups", keep_last=5)
        assert backup_file.is_file()
        assert backup_file.stat().st_size > 0
    finally:
        app.state.ctx.db.engine.dispose()


def test_framemint_ui_brand_clean_auth_and_responsive_css(tmp_path: Path, monkeypatch) -> None:
    app, _ = _build_saas_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        html = client.get("/").text
        css = client.get("/static/styles.css").text
        js = client.get("/static/app.js").text

        # Framemint brand & clean auth without RBAC clutter
        assert "Framemint" in html
        assert "verify-email-form" in html
        assert "terms-modal" in html
        assert "mobile-bottom-nav" in html
        assert "Tài khoản mới mặc định có quyền Viewer" not in html
        assert "Phân quyền đội nhóm RBAC" not in html

        # Responsive breakpoints & mobile nav labels matching mockup
        assert "@media (max-width: 1024px)" in css
        assert "@media (max-width: 768px)" in css
        for label in ("Cắt", "AI", "Phụ đề", "Âm thanh", "Mẫu"):
            assert label in html

        # Key Framemint FE -> BE bindings present in app.js
        assert "/api/auth/verify-email" in js
        assert "/api/editor/estimate-cost" in js
        assert "/api/account/quota" in js
        assert "/api/account/data" in js
    finally:
        app.state.ctx.db.engine.dispose()
