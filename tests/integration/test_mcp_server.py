"""Tests for MCP Server (mcp v2 MCPServer) tool registration and invocation."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from pydantic_settings import SettingsConfigDict

from claude_integration.mcp_server import (
    VideoEditorMCPToolbox,
    build_mcp_manifest,
    create_mcp_server,
)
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


def test_mcp_server_registers_all_tools_and_executes_flow(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "profiles"
    sample_dst = profiles_dir / "sample_viral_tiktok"
    sample_dst.mkdir(parents=True)
    for f in (Path("profiles") / "sample_viral_tiktok").iterdir():
        if f.is_file():
            (sample_dst / f.name).write_bytes(f.read_bytes())

    in_dir = tmp_path / "input"
    out_dir = tmp_path / "output"
    mem_dir = tmp_path / "memory"
    exp_dir = tmp_path / "export"
    for d in (in_dir, out_dir, mem_dir, exp_dir):
        d.mkdir(parents=True)

    demo_vid = in_dir / "mcp_demo.mp4"
    _make_demo_mp4(demo_vid)

    class McpSettings(Settings):
        model_config = SettingsConfigDict(env_file=None, extra="ignore")
        use_gpu: str = "false"
        anthropic_api_key: str = ""

        @property
        def profiles_dir(self) -> Path:
            return profiles_dir

        @property
        def input_dir(self) -> Path:
            return in_dir

        @property
        def output_dir(self) -> Path:
            return out_dir

        @property
        def memory_dir(self) -> Path:
            return mem_dir

        @property
        def runtime_config_path(self) -> Path:
            return tmp_path / "runtime_config.json"

    toolbox = VideoEditorMCPToolbox(settings=McpSettings())
    server = create_mcp_server(toolbox=toolbox)

    # Verify MCPServer v2 registers every manifest tool
    async def _list():
        return await server.list_tools()

    tools = asyncio.run(_list())
    registered_names = {t.name for t in tools}
    expected_names = set(build_mcp_manifest()["tools"])
    assert expected_names.issubset(registered_names)

    # Exercise toolbox tools end-to-end
    cfg_res = toolbox.configure_export_dir(str(exp_dir))
    assert cfg_res["status"] == "configured" and cfg_res["writable"] is True

    list_res = toolbox.list_editing_profiles()
    assert list_res["status"] == "ok" and list_res["count"] >= 1

    plan_res = toolbox.plan_video_edit(
        str(demo_vid),
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        enable_asr=False,
        use_claude=False,
    )
    assert plan_res["status"] == "planned"

    render_res = toolbox.render_video(
        plan_res["plan"], preview=True, auto_export=True, auto_repair=True
    )
    assert render_res["status"] == "rendered"
    assert Path(render_res["exported_path"]).is_file()
    assert Path(render_res["qc_report_path"]).is_file()

    qc_res = toolbox.run_quality_control(
        render_res["output_path"], plan_json=plan_res["plan"], preview=True
    )
    assert qc_res["status"] == "ok"
    assert qc_res["report"]["overall_passed"] is True

    # Graceful error dict when profile does not exist
    err_res = toolbox.get_editing_profile("nonexistent_profile_xyz")
    assert err_res["status"] == "error"

    # Exercise Hybrid Quick-Edit MCP tools (video-edit skill integration)
    qinfo = toolbox.quick_video_info(str(demo_vid))
    assert qinfo["status"] == "ok"
    assert qinfo["video"]["width"] == 320

    qcut = toolbox.quick_edit_video(
        "cut",
        input_path=str(demo_vid),
        params={"start": 0.2, "end": 1.4},
    )
    assert qcut["status"] == "ok"
    assert Path(qcut["output_path"]).is_file()

    qresize = toolbox.quick_edit_video(
        "resize",
        input_path=qcut["output_path"],
        params={"preset": "9:16", "mode": "crop"},
    )
    assert qresize["status"] == "ok"
    assert qresize["width"] == 1080 and qresize["height"] == 1920

    qtext = toolbox.quick_edit_video(
        "text",
        input_path=qresize["output_path"],
        params={"text": "Xin chào Claude Pro", "position": "bottom", "size": 36},
    )
    assert qtext["status"] == "ok"
    assert Path(qtext["output_path"]).is_file()

    qframes = toolbox.quick_extract_frames(qtext["output_path"], fps=1.0)
    assert qframes["status"] == "ok"
    assert qframes["frame_count"] >= 1

    qerr = toolbox.quick_edit_video("unknown_op", input_path=str(demo_vid))
    assert qerr["status"] == "error"
