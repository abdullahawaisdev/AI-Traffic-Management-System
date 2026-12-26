"""Authentication and user schemas."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from .common import ORMModel

RoleName = Literal["admin", "operator", "viewer"]

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)
    role: Literal["operator", "viewer"] = "viewer"

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        if not _USERNAME_RE.match(value):
            raise ValueError("Username may contain letters, digits, dot, underscore and hyphen")
        return value


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORMModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login: datetime | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserUpdateSelf(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserAdminUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    role: RoleName | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class AdminUserCreate(RegisterIn):
    role: RoleName = "viewer"
