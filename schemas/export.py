"""Pydantic schemas for System Health, Ping, and Local PC Auto-Export configuration."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PingRequest(BaseModel):
    """Bidirectional FE <-> BE test request."""

    message: str = Field(min_length=1, max_length=500)
    client_time: str | None = None


class PingResponse(BaseModel):
    """Bidirectional FE <-> BE test response."""

    backend_status: str = "connected"
    echo: str
    reply: str
    client_time: str | None = None
    received_at: datetime


class ExportConfigRequest(BaseModel):
    """Request to configure the local computer auto-export directory."""

    export_dir: str = Field(min_length=1)
    create_if_missing: bool = True


class ExportConfigResponse(BaseModel):
    """Status of the configured local auto-export directory."""

    export_dir: str
    exists: bool
    writable: bool
    source: Literal["runtime_config", "env", "default_output"]


class ExportTestResponse(BaseModel):
    """Result of writing a verification artifact to the local export folder."""

    status: str
    saved_path: str
    export_dir: str
    filename: str
    size_bytes: int


class HealthResponse(BaseModel):
    """Backend health check payload."""

    status: str
    service: str
    python_version: str
    platform: str
    server_time: datetime
    workspace_dir: str
    auto_export_dir: str
    profiles_count: int
    database_backend: str = "sqlite"
