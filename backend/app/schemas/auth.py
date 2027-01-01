"""Pydantic v2 schemas for authentication and session management."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator


_PIN_RE = re.compile(r"^\d{4,6}$")
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")


class AuthStatusResponse(BaseModel):
    initialized: bool
    authenticated: bool
    allow_registration: bool = True
    pin_enabled: bool
    is_remote: bool
    app_name: str
    version: str


class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(default="Owner", min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    pin: str | None = Field(default=None)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _USERNAME_RE.match(cleaned):
            raise ValueError(
                "Username must be 3-32 characters (letters, numbers, dot, underscore, hyphen)."
            )
        return cleaned

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Display name cannot be empty.")
        return cleaned

    @field_validator("pin")
    @classmethod
    def validate_pin(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not _PIN_RE.match(value):
            raise ValueError("PIN must be 4 to 6 digits.")
        return value


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    device_label: str | None = Field(default=None, max_length=120)


class PinLoginRequest(BaseModel):
    username: str | None = Field(default=None, max_length=64)
    pin: str = Field(min_length=4, max_length=6)
    device_label: str | None = Field(default=None, max_length=120)

    @field_validator("pin")
    @classmethod
    def validate_pin(cls, value: str) -> str:
        if not _PIN_RE.match(value):
            raise ValueError("PIN must be 4 to 6 digits.")
        return value


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ConfigurePinRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    enabled: bool
    pin: str | None = None

    @field_validator("pin")
    @classmethod
    def validate_pin(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not _PIN_RE.match(value):
            raise ValueError("PIN must be 4 to 6 digits.")
        return value


class SessionInfo(BaseModel):
    id: str
    device_label: str | None
    ip_address: str | None
    is_remote: bool
    created_at: str
    last_seen_at: str
    expires_at: str
    is_current: bool = False


class AuthUserInfo(BaseModel):
    id: str
    username: str
    display_name: str
    pin_enabled: bool
    created_at: str


class AuthMeResponse(BaseModel):
    user: AuthUserInfo
    csrf_token: str
    session: SessionInfo


class MessageResponse(BaseModel):
    message: str
