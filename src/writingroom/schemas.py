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


class InviteCreateRequest(BaseModel):
    recipient_email: EmailStr
    recipient_name: str = Field(min_length=1, max_length=120)
    expires_in_hours: int = Field(default=72, ge=1, le=720)
    require_nda: bool = True


class InviteCreateResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    recipient_email: EmailStr
    recipient_name: str
    token: str
    expires_at: datetime
    require_nda: bool
    is_revoked: bool
    created_at: datetime


class InviteSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    recipient_email: EmailStr
    recipient_name: str
    expires_at: datetime
    require_nda: bool
    nda_accepted_at: datetime | None = None
    is_revoked: bool
    created_at: datetime


class AcceptNdaRequest(BaseModel):
    accepted: bool
    signer_name: str = Field(min_length=1, max_length=120)


class AcceptNdaResponse(BaseModel):
    nda_accepted: bool
    nda_accepted_at: datetime


class WatermarkInfo(BaseModel):
    viewer_label: str
    viewer_email: str | None = None
    timestamp: datetime
    watermark_text: str
    fingerprint_id: str


class ReaderScriptResponse(BaseModel):
    project_id: uuid.UUID
    project_title: str
    draft_id: uuid.UUID
    version_number: int
    version_label: str
    is_teaser: bool
    total_scenes: int
    scenes: list[dict[str, Any]]
    watermark: WatermarkInfo


class TelemetryLogRequest(BaseModel):
    max_scene_reached: int = Field(ge=1)
    duration_seconds: int = Field(ge=0)


class TelemetryEventResponse(BaseModel):
    id: uuid.UUID
    draft_id: uuid.UUID
    invite_id: uuid.UUID | None = None
    recipient_email: str | None = None
    recipient_name: str | None = None
    max_scene_reached: int
    duration_seconds: int
    last_read_at: datetime


class TierCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price_cents: int = Field(ge=100, le=100000)
    scene_limit: int | None = Field(default=None, ge=1)
    description: str | None = Field(default=None, max_length=500)


class TierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    writer_id: uuid.UUID
    name: str
    price_cents: int
    scene_limit: int | None = None
    description: str | None = None
    created_at: datetime


class CheckoutRequest(BaseModel):
    tier_id: uuid.UUID


class CheckoutResponse(BaseModel):
    subscription_id: uuid.UUID
    status: str
    checkout_url: str


class DevLogCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=4000)


class DevLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    writer_id: uuid.UUID
    title: str
    body: str
    created_at: datetime


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    message: str
    is_read: bool
    created_at: datetime
