import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from writingroom.models import UserRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    handle: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    role: UserRole


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: UserRole
    handle: str
    display_name: str
    bio: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PublicWriterProfileResponse(BaseModel):
    handle: str
    display_name: str
    bio: str | None = None


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    bio: str | None = Field(default=None, max_length=1000)
    handle: str | None = Field(default=None, min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class ProjectCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    logline: str = Field(min_length=1, max_length=1000)
    genre: str = Field(min_length=1, max_length=64)
    teaser_scene_count: int = Field(default=1, ge=0, le=50)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    writer_id: uuid.UUID
    title: str
    logline: str
    genre: str
    teaser_scene_count: int
    created_at: datetime


class DraftResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    version_label: str
    notes: str | None = None
    source_format: str
    scene_count: int
    diff_summary: dict[str, int] | None = None
    created_at: datetime


class DraftDiffResponse(BaseModel):
    draft_id: uuid.UUID
    version_number: int
    version_label: str
    summary: dict[str, int]
    scenes: list[dict[str, Any]]
