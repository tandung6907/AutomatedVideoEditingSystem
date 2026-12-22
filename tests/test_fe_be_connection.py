"""Automated tests for Register-first Frontend, SQLite DB, bcrypt hash, JWT, and RBAC."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict
from sqlalchemy import select

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import Settings
from core.database import detect_database_backend, normalize_database_url
from models import AuditLogModel, EditingVideoModel, ExportedVideoModel, UserModel


def _build_isolated_app(tmp_path: Path, monkeypatch):
    import api.server as server_module

    db_file = tmp_path / "test_app.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    profiles_root.mkdir(parents=True, exist_ok=True)

    # Copy sample_viral_tiktok so profile endpoints have fixture data
    real_sample = _PROJECT_ROOT / "profiles" / "sample_viral_tiktok"
    if real_sample.is_dir():
        target_sample = profiles_root / "sample_viral_tiktok"
        target_sample.mkdir(parents=True, exist_ok=True)
        for item in real_sample.iterdir():
            if item.is_file():
                (target_sample / item.name).write_bytes(item.read_bytes())

    class IsolatedSettings(Settings):
        model_config = SettingsConfigDict(
            env_file=None,
            extra="ignore",
            populate_by_name=True,
        )
        require_email_verification: bool = False
        email_check_mx: bool = False
        default_register_role: str = "viewer"

        @property
        def resolved_database_url(self) -> str:
            return f"sqlite:///{db_file.as_posix()}"

        @property
        def runtime_config_path(self) -> Path:
            return runtime_cfg

        @property
        def profiles_dir(self) -> Path:
            return profiles_root

    monkeypatch.setattr(
        server_module,
        "get_settings",
        lambda: IsolatedSettings(
            require_email_verification=False,
            email_check_mx=False,
            default_register_role="viewer",
        ),
    )
    app = server_module.create_app()
    return app


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_frontend_static_assets_and_register_start(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        index_res = client.get("/")
        assert index_res.status_code == 200
        assert "AI Video Editing Automation" in index_res.text
        assert "/static/app.js" in index_res.text
        assert "window.__PY_BOOTSTRAP__" in index_res.text
        assert '"default_view": "register"' in index_res.text
        assert '"auth_required": true' in index_res.text
        assert "<!--__PY_BOOTSTRAP__-->" not in index_res.text

        reg_res = client.get("/register")
        assert reg_res.status_code == 200
        assert '"default_view": "register"' in reg_res.text

        login_res = client.get("/login")
        assert login_res.status_code == 200
        assert '"default_view": "login"' in login_res.text

        js_res = client.get("/static/app.js")
        assert js_res.status_code == 200
        assert "/api/health" in js_res.text
        assert "/api/auth/register" in js_res.text

        css_res = client.get("/static/styles.css")
        assert css_res.status_code == 200

        health_res = client.get("/api/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "ok"
    finally:
        app.state.db.dispose()


def test_auth_register_hash_jwt_and_login(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        reg_res = client.post(
            "/api/auth/register",
            json={
                "username": "creator01",
                "email": "creator01@example.com",
                "full_name": "Nguyen Creator",
                "password": "StrongPassword123",
            },
        )
        assert reg_res.status_code == 201
        reg_data = reg_res.json()
        assert reg_data["token_type"] == "bearer"
        assert reg_data["access_token"]
        assert reg_data["user"]["username"] == "creator01"
        assert reg_data["user"]["role"] == "viewer"
        assert "password_hash" not in reg_data["user"]

        # Verify password is stored as bcrypt hash in SQLite (not plaintext)
        with app.state.db.session_scope() as session:
            db_user = session.scalar(select(UserModel).where(UserModel.username == "creator01"))
            assert db_user is not None
            assert db_user.password_hash != "StrongPassword123"
            assert db_user.password_hash.startswith("$2")

        # Duplicate username / email rejected with 409
        dup_user = client.post(
            "/api/auth/register",
            json={
                "username": "creator01",
                "email": "other@example.com",
                "full_name": "Other",
                "password": "Password123",
            },
        )
        assert dup_user.status_code == 409

        dup_email = client.post(
            "/api/auth/register",
            json={
                "username": "creator02",
                "email": "creator01@example.com",
                "full_name": "Other",
                "password": "Password123",
            },
        )
        assert dup_email.status_code == 409

        # Wrong password rejected with 401
        bad_login = client.post(
            "/api/auth/login",
            json={"identifier": "creator01", "password": "WrongPassword"},
        )
        assert bad_login.status_code == 401

        # Login with email succeeds and /api/auth/me returns user
        ok_login = client.post(
            "/api/auth/login",
            json={"identifier": "creator01@example.com", "password": "StrongPassword123"},
        )
        assert ok_login.status_code == 200
        token = ok_login.json()["access_token"]

        me_res = client.get("/api/auth/me", headers=_auth_header(token))
        assert me_res.status_code == 200
        assert me_res.json()["username"] == "creator01"
        assert me_res.json()["role"] == "viewer"
    finally:
        app.state.db.dispose()


def test_rbac_permissions_enforcement(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # Unauthenticated calls blocked with 401
        assert client.get("/api/profiles").status_code == 401
        assert client.post("/api/ping", json={"message": "hi"}).status_code == 401
        assert client.get("/api/admin/users").status_code == 401

        # Register normal user -> viewer
        reg_res = client.post(
            "/api/auth/register",
            json={
                "username": "viewer_user",
                "email": "viewer@example.com",
                "full_name": "Viewer User",
                "password": "ViewerPass123",
            },
        )
        assert reg_res.status_code == 201
        viewer_token = reg_res.json()["access_token"]
        viewer_id = reg_res.json()["user"]["id"]

        # Viewer allowed to view and ping
        assert client.get("/api/profiles", headers=_auth_header(viewer_token)).status_code == 200
        assert client.get("/api/workspace/files", headers=_auth_header(viewer_token)).status_code == 200
        assert (
            client.post("/api/ping", json={"message": "hi"}, headers=_auth_header(viewer_token)).status_code
            == 200
        )

        # Viewer blocked (403) from creating profiles, testing export, configuring export, and admin APIs
        assert (
            client.post(
                "/api/profiles/create",
                json={"profile_name": "blocked_p", "display_name": "Blocked"},
                headers=_auth_header(viewer_token),
            ).status_code
            == 403
        )
        assert client.post("/api/export/test", headers=_auth_header(viewer_token)).status_code == 403
        assert (
            client.post(
                "/api/config/export-dir",
                json={"export_dir": str(tmp_path / "x")},
                headers=_auth_header(viewer_token),
            ).status_code
            == 403
        )
        assert client.get("/api/admin/users", headers=_auth_header(viewer_token)).status_code == 403

        # Login seeded Admin and promote viewer_user -> editor
        admin_login = client.post(
            "/api/auth/login",
            json={"identifier": "admin", "password": "Admin@123"},
        )
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["access_token"]

        promote_res = client.patch(
            f"/api/admin/users/{viewer_id}/role",
            json={"role": "editor"},
            headers=_auth_header(admin_token),
        )
        assert promote_res.status_code == 200
        assert promote_res.json()["user"]["role"] == "editor"

        # Editor can create profiles and test export, still blocked (403) on export:config and users:manage
        create_p = client.post(
            "/api/profiles/create",
            json={
                "profile_name": "editor_style",
                "display_name": "Editor Style",
                "default_aspect_ratio": "16:9",
            },
            headers=_auth_header(viewer_token),
        )
        assert create_p.status_code == 201
        assert (
            client.post(
                "/api/config/export-dir",
                json={"export_dir": str(tmp_path / "x")},
                headers=_auth_header(viewer_token),
            ).status_code
            == 403
        )
        assert client.get("/api/admin/users", headers=_auth_header(viewer_token)).status_code == 403

        # Admin locks user -> subsequent API calls and login blocked (403)
        lock_res = client.patch(
            f"/api/admin/users/{viewer_id}/status",
            json={"is_active": False},
            headers=_auth_header(admin_token),
        )
        assert lock_res.status_code == 200
        assert lock_res.json()["user"]["is_active"] is False

        assert client.get("/api/profiles", headers=_auth_header(viewer_token)).status_code == 403
        locked_login = client.post(
            "/api/auth/login",
            json={"identifier": "viewer_user", "password": "ViewerPass123"},
        )
        assert locked_login.status_code == 403

        # Admin can inspect audit logs
        logs_res = client.get("/api/admin/audit-logs", headers=_auth_header(admin_token))
        assert logs_res.status_code == 200
        actions = [item["action"] for item in logs_res.json()["logs"]]
        assert "auth_register" in actions
        assert "admin_update_role" in actions
        assert "admin_update_status" in actions
    finally:
        app.state.db.dispose()


def test_local_auto_export_and_profiles_as_admin(tmp_path: Path, monkeypatch) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        admin_login = client.post(
            "/api/auth/login",
            json={"identifier": "admin", "password": "Admin@123"},
        )
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["access_token"]
        headers = _auth_header(admin_token)

        export_target = tmp_path / "my_pc_videos"
        set_res = client.post(
            "/api/config/export-dir",
            json={"export_dir": str(export_target), "create_if_missing": True},
            headers=headers,
        )
        assert set_res.status_code == 200
        assert Path(set_res.json()["export_dir"]) == export_target.resolve()
        assert set_res.json()["writable"] is True

        write_res = client.post("/api/export/test", headers=headers)
        assert write_res.status_code == 200
        saved_file = Path(write_res.json()["saved_path"])
        assert saved_file.exists()
        assert "Auto-Export Verification" in saved_file.read_text(encoding="utf-8")

        arch_res = client.get("/api/system/architecture", headers=headers)
        assert arch_res.status_code == 200
        mod_paths = " ".join(m["path"] for m in arch_res.json()["modules"])
        assert "core/database.py" in mod_paths
        assert "core/auth.py" in mod_paths
    finally:
        app.state.db.dispose()


def test_database_url_normalization_and_prod_hint(tmp_path: Path, monkeypatch) -> None:
    assert (
        normalize_database_url("postgres://user:pass@host/db?sslmode=require")
        == "postgresql+psycopg://user:pass@host/db?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert normalize_database_url("sqlite:///data/app.db") == "sqlite:///data/app.db"
    assert detect_database_backend("postgres://user:pass@host/db") == "postgresql"
    assert detect_database_backend("sqlite:///data/app.db") == "sqlite"

    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)
        index_res = client.get("/")
        assert index_res.status_code == 200
        assert '"show_demo_admin_hint": true' in index_res.text

        health_res = client.get("/api/health")
        assert health_res.status_code == 200
        assert health_res.json()["database_backend"] == "sqlite"
    finally:
        app.state.db.dispose()


def test_models_package_and_rolling_five_videos(tmp_path: Path, monkeypatch) -> None:
    assert UserModel.__tablename__ == "users"
    assert AuditLogModel.__tablename__ == "audit_logs"
    assert EditingVideoModel.__tablename__ == "editing_videos"
    assert ExportedVideoModel.__tablename__ == "exported_videos"

    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        # Register viewer -> can GET, blocked (403) on POST
        reg_res = client.post(
            "/api/auth/register",
            json={
                "username": "video_viewer",
                "email": "vv@example.com",
                "full_name": "Video Viewer",
                "password": "Password123",
            },
        )
        assert reg_res.status_code == 201
        viewer_headers = _auth_header(reg_res.json()["access_token"])

        assert client.get("/api/videos/editing", headers=viewer_headers).status_code == 200
        assert client.get("/api/videos/exported", headers=viewer_headers).status_code == 200
        assert (
            client.post(
                "/api/videos/editing",
                json={"title": "Blocked", "source_path": "input/a.mp4"},
                headers=viewer_headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/videos/exported",
                json={"title": "Blocked", "output_path": "output/a.mp4"},
                headers=viewer_headers,
            ).status_code
            == 403
        )

        # Admin adds 6 editing videos -> 6th call evicts Video 1, leaving newest 5
        admin_login = client.post(
            "/api/auth/login",
            json={"identifier": "admin", "password": "Admin@123"},
        )
        assert admin_login.status_code == 200
        admin_headers = _auth_header(admin_login.json()["access_token"])

        for idx in range(1, 7):
            res = client.post(
                "/api/videos/editing",
                json={
                    "title": f"Video {idx}",
                    "source_path": f"input/video_{idx}.mp4",
                    "aspect_ratio": "9:16",
                    "progress_percent": idx * 10,
                },
                headers=admin_headers,
            )
            assert res.status_code == 201
            body = res.json()
            if idx <= 5:
                assert body["evicted"] == []
                assert body["total_stored"] == idx
            else:
                assert [item["title"] for item in body["evicted"]] == ["Video 1"]
                assert body["total_stored"] == 5

        editing_list = client.get("/api/videos/editing", headers=admin_headers).json()
        assert editing_list["max_items"] == 5
        assert editing_list["count"] == 5
        assert [v["title"] for v in editing_list["videos"]] == [
            "Video 6",
            "Video 5",
            "Video 4",
            "Video 3",
            "Video 2",
        ]

        # Admin adds 6 exported videos -> 6th call evicts Export 1, leaving newest 5
        for idx in range(1, 7):
            res = client.post(
                "/api/videos/exported",
                json={
                    "title": f"Export {idx}",
                    "output_path": f"output/export_{idx}.mp4",
                    "aspect_ratio": "16:9",
                    "qc_passed": True,
                    "qc_score": 99.0,
                },
                headers=admin_headers,
            )
            assert res.status_code == 201
            body = res.json()
            if idx <= 5:
                assert body["evicted"] == []
                assert body["total_stored"] == idx
            else:
                assert [item["title"] for item in body["evicted"]] == ["Export 1"]
                assert body["total_stored"] == 5

        exported_list = client.get("/api/videos/exported", headers=admin_headers).json()
        assert exported_list["max_items"] == 5
        assert exported_list["count"] == 5
        assert [v["title"] for v in exported_list["videos"]] == [
            "Export 6",
            "Export 5",
            "Export 4",
            "Export 3",
            "Export 2",
        ]
    finally:
        app.state.db.dispose()


def test_windows_proactor_disconnect_filter(monkeypatch) -> None:
    import api.server as server_module

    monkeypatch.setattr(server_module.sys, "platform", "win32")

    captured: list[dict] = []

    class FakeLoop:
        def __init__(self) -> None:
            self.handler = lambda _loop, ctx: captured.append(ctx)

        def get_exception_handler(self):
            return self.handler

        def set_exception_handler(self, handler) -> None:
            self.handler = handler

        def default_exception_handler(self, ctx: dict) -> None:
            captured.append(ctx)

    loop = FakeLoop()
    server_module._install_windows_proactor_disconnect_filter(loop)  # type: ignore[arg-type]

    # Benign WinError 10054 from _ProactorBasePipeTransport._call_connection_lost is suppressed
    benign_exc = ConnectionResetError(10054, "An existing connection was forcibly closed")
    benign_exc.winerror = 10054  # type: ignore[attr-defined]
    loop.handler(
        loop,
        {
            "message": "Exception in callback _ProactorBasePipeTransport._call_connection_lost()",
            "exception": benign_exc,
        },
    )
    assert captured == []

    # Real runtime errors and non-10054 errors are still forwarded
    real_ctx = {"message": "Unhandled error", "exception": RuntimeError("boom")}
    loop.handler(loop, real_ctx)
    assert captured == [real_ctx]

    other_reset = ConnectionResetError(10053, "Other reset")
    other_reset.winerror = 10053  # type: ignore[attr-defined]
    other_ctx = {
        "message": "Exception in callback _ProactorBasePipeTransport._call_connection_lost()",
        "exception": other_reset,
    }
    loop.handler(loop, other_ctx)
    assert captured == [real_ctx, other_ctx]
