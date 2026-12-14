"""Pydantic schemas for Authentication, JWT tokens, and RBAC user management."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    """User registration payload (default role is always 'viewer')."""

    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=72)
    terms_accepted: bool = True


class VerifyEmailRequest(BaseModel):
    """6-digit OTP payload to confirm ownership of a real email address."""

    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ResendVerificationRequest(BaseModel):
    """Request to resend a fresh 6-digit email verification OTP."""

    email: EmailStr


class LoginRequest(BaseModel):
    """Login payload accepting username or email."""

    identifier: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=1, max_length=72)


class UserPublic(BaseModel):
    """Safe user representation exposed to clients (never contains password_hash)."""

    id: int
    username: str
    email: str
    full_name: str
    role: Literal["viewer", "editor", "admin"]
    is_active: bool
    email_verified: bool = True
    terms_accepted: bool = True
    permissions: list[str] = Field(default_factory=list)
    created_at: datetime
    last_login_at: datetime | None = None


class AuthTokenResponse(BaseModel):
    """JWT access token response paired with the authenticated user."""

    access_token: str = ""
    token_type: str = "bearer"
    expires_in: int = 0
    email_verification_required: bool = False
    message: str = ""
    user: UserPublic


class UpdateUserRoleRequest(BaseModel):
    """Admin request to update a user's RBAC role."""

    role: Literal["viewer", "editor", "admin"]


class UpdateUserStatusRequest(BaseModel):
    """Admin request to activate or deactivate a user account."""

    is_active: bool
