"""Integration tests for Local Claude Pro CLI Bridge, Web Quick-Edit API, and Render removal."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from claude_integration.local_cli_bridge import LocalClaudeCLIBridge, LocalClaudeCLIError
from config.settings import Settings
from core.media_tools import resolve_ffmpeg_bin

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

    db_file = tmp_path / "local_ai_test.db"
    runtime_cfg = tmp_path / "runtime_config.json"
    profiles_root = tmp_path / "profiles"
    in_root = tmp_path / "input"
    out_root = tmp_path / "output"
    mem_root = tmp_path / "memory"
    assets_root = tmp_path / "assets"
    for d in (profiles_root, in_root, out_root, mem_root, assets_root / "bgm", assets_root / "fonts"):
        d.mkdir(parents=True, exist_ok=True)

    real_sample = _PROJECT_ROOT / "profiles" / "sample_viral_tiktok"
    if real_sample.is_dir():
        dst = profiles_root / "sample_viral_tiktok"
        dst.mkdir(parents=True, exist_ok=True)
        for item in real_sample.iterdir():
            if item.is_file():
                (dst / item.name).write_bytes(item.read_bytes())

    real_bgm = _PROJECT_ROOT / "assets" / "bgm" / "upbeat_starter_loop.wav"
    if real_bgm.is_file():
        (assets_root / "bgm" / real_bgm.name).write_bytes(real_bgm.read_bytes())

    class IsolatedLocalSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore", populate_by_name=True)
        anthropic_api_key: str = ""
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
        lambda: IsolatedLocalSettings(
            require_email_verification=False,
            email_check_mx=False,
            default_register_role="editor",
        ),
    )
    return server_module.create_app()


def test_render_cloud_files_removed() -> None:
    assert not (_PROJECT_ROOT / "render.yaml").exists()
    assert not (_PROJECT_ROOT / "requirements-web.txt").exists()
    assert not (_PROJECT_ROOT / "docs" / "DEPLOY_RENDER_NEON.md").exists()


def test_local_claude_cli_bridge_status_and_planning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("claude_integration.local_cli_bridge.resolve_claude_bin", lambda _s=None: "claude")

    # 1. Auth status: loggedIn True vs False
    bridge_ok = LocalClaudeCLIBridge(
        runner=lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout=json.dumps({"loggedIn": True, "authMethod": "claudeai"}), stderr=""
        )
    )
    st_ok = bridge_ok.get_status()
    assert st_ok["ready"] is True
    assert st_ok["auth_method"] == "claudeai"

    bridge_logged_out = LocalClaudeCLIBridge(
        runner=lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 1, stdout=json.dumps({"loggedIn": False, "authMethod": "none"}), stderr=""
        )
    )
    st_out = bridge_logged_out.get_status()
    assert st_out["ready"] is False
    assert "claude auth login" in st_out["hint"]

    # 2. Plan execute mode
    plan_payload = {
        "mode": "execute",
        "reply": "Cắt 1.5s đầu và chuyển sang 9:16.",
        "assumptions": ["Dùng crop giữa khung hình"],
        "steps": [
            {"operation": "cut", "params": {"start": 0.0, "end": 1.5}},
            {"operation": "resize", "params": {"preset": "9:16", "mode": "crop"}},
        ],
    }
    bridge_plan = LocalClaudeCLIBridge(
        runner=lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout=f"```json\n{json.dumps(plan_payload, ensure_ascii=False)}\n```", stderr=""
        )
    )
    res_plan = bridge_plan.plan_quick_edit("Cắt 1.5s rồi chuyển 9:16", {"file": "demo.mp4", "duration_sec": 3.0})
    assert res_plan["mode"] == "execute"
    assert len(res_plan["steps"]) == 2
    assert res_plan["steps"][0]["operation"] == "cut"

    # 3. Plan clarify mode
    bridge_clarify = LocalClaudeCLIBridge(
        runner=lambda *a, **kw: subprocess.CompletedProcess(
            a[0],
            0,
            stdout=json.dumps({"mode": "clarify", "reply": "Bạn muốn cắt từ giây nào?", "steps": []}),
            stderr="",
        )
    )
    res_clarify = bridge_clarify.plan_quick_edit("Cắt đoạn hay nhất", {"file": "demo.mp4"})
    assert res_clarify["mode"] == "clarify"
    assert res_clarify["steps"] == []

    # 4. Reject invalid/disallowed operation
    bridge_bad_op = LocalClaudeCLIBridge(
        runner=lambda *a, **kw: subprocess.CompletedProcess(
            a[0],
            0,
            stdout=json.dumps(
                {"mode": "execute", "reply": "x", "steps": [{"operation": "rm_rf", "params": {}}]}
            ),
            stderr="",
        )
    )
    with pytest.raises(LocalClaudeCLIError, match="không hợp lệ"):
        bridge_bad_op.plan_quick_edit("Làm gì đó", {"file": "demo.mp4"})


def test_web_quick_edit_and_ai_edit_endpoints_e2e(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _build_isolated_app(tmp_path, monkeypatch)
    try:
        client = TestClient(app)

        reg = client.post(
            "/api/auth/register",
            json={
                "username": "local_creator",
                "email": "creator@example.com",
                "full_name": "Local Creator",
                "password": "Password123",
            },
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        user_id = reg.json()["user"]["id"]

        # Place a valid MP4 inside user's private input directory
        user_in_dir = tmp_path / "input" / f"user_{user_id}"
        demo_mp4 = user_in_dir / "web_demo.mp4"
        _make_demo_mp4(demo_mp4, duration=2.5)

        # Mock local CLI bridge status + plan_quick_edit on app.state.ctx.studio_service
        studio_svc = app.state.ctx.studio_service
        monkeypatch.setattr(
            studio_svc.local_cli_bridge,
            "get_status",
            lambda: {
                "enabled": True,
                "available": True,
                "binary": "claude",
                "logged_in": True,
                "auth_method": "claudeai",
                "ready": True,
                "hint": "OK",
            },
        )

        # 1. GET /api/studio/ai-status
        st_res = client.get("/api/studio/ai-status", headers=headers)
        assert st_res.status_code == 200
        st_json = st_res.json()
        assert st_json["claude_cli"]["ready"] is True
        assert "cut" in st_json["supported_operations"]
        assert "upbeat_starter_loop.wav" in st_json["assets"]["bgm"]

        # 2. POST /api/studio/quick-edit -> info, cut, resize, text, audio, frames
        q_info = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={"operation": "info", "video_path": str(demo_mp4)},
        )
        assert q_info.status_code == 200
        assert q_info.json()["video"]["width"] == 320

        q_cut = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={"operation": "cut", "video_path": str(demo_mp4), "params": {"start": 0.2, "end": 1.6}},
        )
        assert q_cut.status_code == 200
        assert q_cut.json()["is_video"] is True
        assert Path(q_cut.json()["output_path"]).is_file()

        clip_b = user_in_dir / "web_demo_b.mp4"
        _make_demo_mp4(clip_b, duration=1.2)
        q_concat = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={
                "operation": "concat",
                "video_path": str(demo_mp4),
                "input_paths": [str(demo_mp4), str(clip_b)],
            },
        )
        assert q_concat.status_code == 200, q_concat.text
        assert q_concat.json()["is_video"] is True
        assert Path(q_concat.json()["output_path"]).is_file()

        q_audio = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={"operation": "audio", "video_path": str(demo_mp4)},
        )
        assert q_audio.status_code == 200
        assert q_audio.json()["is_video"] is False
        audio_path = q_audio.json()["output_path"]
        assert Path(audio_path).is_file()
        assert client.get(f"/api/media/stream?path={audio_path}&token={token}").status_code == 200

        q_frames = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={"operation": "frames", "video_path": str(demo_mp4), "params": {"fps": 1.0}},
        )
        assert q_frames.status_code == 200
        assert q_frames.json()["result"]["frame_count"] >= 2

        # Path traversal / external file must be rejected with 403/404
        bad_music = client.post(
            "/api/studio/quick-edit",
            headers=headers,
            json={
                "operation": "music",
                "video_path": str(demo_mp4),
                "params": {"audio": "C:/Windows/win.ini"},
            },
        )
        assert bad_music.status_code in (403, 404)

        # 3. POST /api/studio/ai-edit (dry_run + full multi-step execution)
        monkeypatch.setattr(
            studio_svc.local_cli_bridge,
            "plan_quick_edit",
            lambda *a, **kw: {
                "mode": "execute",
                "reply": "Cắt 1.4s đầu, chuyển 9:16 và chèn chữ tiếng Việt.",
                "assumptions": ["Giữ âm lượng gốc"],
                "steps": [
                    {"operation": "cut", "params": {"start": 0.0, "end": 1.4}},
                    {"operation": "resize", "params": {"preset": "9:16", "mode": "crop"}},
                    {"operation": "text", "params": {"text": "Chào Framemint", "position": "bottom", "size": 36}},
                ],
            },
        )

        ai_plan = client.post(
            "/api/studio/ai-edit",
            headers=headers,
            json={
                "video_path": str(demo_mp4),
                "prompt": "Cắt 1.4s đầu, đổi 9:16 và thêm chữ Chào Framemint",
                "target_aspect_ratio": "9:16",
                "dry_run": True,
            },
        )
        assert ai_plan.status_code == 200
        assert ai_plan.json()["status"] == "planned"
        assert len(ai_plan.json()["steps"]) == 3

        ai_exec = client.post(
            "/api/studio/ai-edit",
            headers=headers,
            json={
                "video_path": str(demo_mp4),
                "prompt": "Cắt 1.4s đầu, đổi 9:16 và thêm chữ Chào Framemint",
                "target_aspect_ratio": "9:16",
                "dry_run": False,
            },
        )
        assert ai_exec.status_code == 200, ai_exec.text
        exec_data = ai_exec.json()
        assert exec_data["status"] == "completed"
        assert exec_data["is_video"] is True
        assert len(exec_data["steps_executed"]) == 3
        out_file = Path(exec_data["output_path"])
        assert out_file.is_file()
        assert exec_data["final_info"]["video"]["width"] == 1080
        assert exec_data["final_info"]["video"]["height"] == 1920

        # Ensure temp working directory was cleaned up
        user_out_dir = tmp_path / "output" / f"user_{user_id}"
        assert not any(p.name.startswith(".tmp_ai_edit_") for p in user_out_dir.iterdir())

        # Stream rendered output via /api/media/stream
        stream_res = client.get(f"/api/media/stream?path={out_file}&token={token}")
        assert stream_res.status_code == 200
    finally:
        app.state.db.dispose()
