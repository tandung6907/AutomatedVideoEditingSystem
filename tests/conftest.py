"""Shared pytest setup.

Pins environment variables that the developer's local `.env` may override, so the suite
is deterministic and never talks to real external services (e.g. Resend email delivery).
Real environment variables take precedence over `.env` in pydantic-settings, and
subprocesses spawned by tests inherit `os.environ`, so setting them here at import time
(before any app module is imported) covers both in-process and subprocess tests.
Individual tests can still override these with `monkeypatch.setenv`.
"""

from __future__ import annotations

import os

_TEST_ENV_OVERRIDES = {
    # No real OTP emails during tests: registration returns a token immediately.
    "REQUIRE_EMAIL_VERIFICATION": "false",
    "EMAIL_CHECK_MX": "false",
    "EMAIL_PROVIDER": "log",
    # RBAC tests expect self-registered accounts to start as `viewer`.
    "DEFAULT_REGISTER_ROLE": "viewer",
}

os.environ.update(_TEST_ENV_OVERRIDES)
