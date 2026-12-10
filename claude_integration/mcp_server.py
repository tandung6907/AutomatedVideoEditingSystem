"""MCP Server exposing video_ai_editor tools to Claude Code (Phase 6)."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def build_mcp_manifest() -> dict[str, list[str]]:
    """Return planned MCP tool names for architecture inspection and Phase 6 registration."""
    return {
        "tools": [
            "list_editing_profiles",
            "get_editing_profile",
            "analyze_sample_video",
            "learn_style_profile",
            "plan_video_edit",
            "render_video",
            "run_quality_control",
            "configure_export_dir",
        ]
    }


def main() -> None:
    """Entry point for running the MCP server over stdio (Phase 6 implementation)."""
    logger.info("MCP Server manifest ready: %s", build_mcp_manifest())
    raise NotImplementedError("Phase 6: Wire FastMCP stdio server with core modules.")


if __name__ == "__main__":
    main()
