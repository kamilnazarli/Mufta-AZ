"""API request/response schemas for accounts. Separate from the ORM models."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.accounts.domain import PASSWORD_MAX_LENGTH, Language, Role

# Deliberately simple shape check (one "@", a dot in the domain, no spaces).
# Real proof of ownership needs email verification, which waits on the
# notification-channel decision (DESIGN.md D-4).
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]
# Length rules beyond the maximum are checked by the password policy so the
# client gets a specific error code (password_too_short, password_too_common).
Password = Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
# E.164, e.g. +994501234567.
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+[1-9]\d{6,14}$")]


class _Input(BaseModel):
    # Unknown fields (e.g. "role") are rejected, never silently ignored.
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(_Input):
    email: Email
    password: Password
    full_name: FullName
    phone: Phone | None = None
    preferred_language: Language = Language.AZ


class LoginRequest(_Input):
    email: Email
    password: Password


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    preferred_language: Language
    created_at: datetime


class UpdateProfileRequest(_Input):
    """Partial update: only the fields sent are changed. `phone: null` clears it.

    Email cannot be changed yet: that needs email verification (DESIGN.md D-4).
    """

    full_name: FullName | None = None
    phone: Phone | None = None
    preferred_language: Language | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "UpdateProfileRequest":
        for name in ("full_name", "preferred_language"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ChangePasswordRequest(_Input):
    current_password: Password
    new_password: Password


# --- Admin --------------------------------------------------------------------------


class AdminUserResponse(BaseModel):
    """A user as admins see them: contact details included, never the password."""

    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    preferred_language: Language
    is_active: bool
    created_at: datetime
    last_seen_at: datetime | None = Field(
        description="Latest activity of a session that still exists; null when logged out"
    )


class DisableUserRequest(_Input):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
