"""Shared domain service exception for HTTP-independent business services."""

from __future__ import annotations


class ServiceError(Exception):
    """Domain error carrying an HTTP-compatible status code and user-facing detail."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
