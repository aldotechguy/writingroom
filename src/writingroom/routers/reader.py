import hashlib
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from writingroom.db import get_db
from writingroom.deps import get_current_user
from writingroom.models import (
    Draft,
    ProducerInvite,
    Project,
    ReadEvent,
    Subscription,
    SubscriptionTier,
    User,
)
from writingroom.routers.invites import hash_invite_token
from writingroom.schemas import (
    AcceptNdaRequest,
    AcceptNdaResponse,
    ReaderScriptResponse,
    TelemetryLogRequest,
    WatermarkInfo,
)

router = APIRouter(prefix="/api/v1/reader", tags=["reader"])


def _get_latest_draft(db: Session, project_id: uuid.UUID) -> Draft:
    draft = (
        db.query(Draft)
        .filter(Draft.project_id == project_id)
        .order_by(Draft.version_number.desc())
        .first()
    )
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No draft available")
    return draft


def _get_renderable_scenes(draft: Draft) -> list[dict]:
    if draft.diff_from_prev and isinstance(draft.diff_from_prev.get("scenes"), list):
        return draft.diff_from_prev["scenes"]
    return draft.parsed_content.get("scenes", [])


def _validate_invite(db: Session, raw_token: str) -> ProducerInvite:
    token_hash = hash_invite_token(raw_token)
    invite = db.query(ProducerInvite).filter(ProducerInvite.token_hash == token_hash).first()
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid invite link")
    if invite.is_revoked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite link revoked")
    if invite.expires_at < datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invite link expired")
    return invite


def _build_watermark(viewer_label: str, viewer_email: str | None) -> WatermarkInfo:
    now = datetime.now(UTC)
    raw = f"{viewer_label}|{viewer_email or 'public'}|{now.isoformat()}"
    fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    text = (
        f"CONFIDENTIAL - {viewer_label} ({viewer_email}) - {now.strftime('%Y-%m-%d %H:%M UTC')}"
        if viewer_email
        else f"PREVIEW - {viewer_label} - {now.strftime('%Y-%m-%d')}"
    )
    return WatermarkInfo(
        viewer_label=viewer_label,
        viewer_email=viewer_email,
        timestamp=now,
        watermark_text=text,
        fingerprint_id=fingerprint,
    )


@router.get("/public/{project_id}", response_model=ReaderScriptResponse)
def read_public_teaser(
    project_id: uuid.UUID, db: Annotated[Session, Depends(get_db)]
) -> ReaderScriptResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    draft = _get_latest_draft(db, project.id)
    all_scenes = _get_renderable_scenes(draft)
    teaser_scenes = all_scenes[: project.teaser_scene_count]

    return ReaderScriptResponse(
        project_id=project.id,
        project_title=project.title,
        draft_id=draft.id,
        version_number=draft.version_number,
        version_label=draft.version_label,
        is_teaser=True,
        total_scenes=len(all_scenes),
        scenes=teaser_scenes,
        watermark=_build_watermark("Public Preview", None),
    )


@router.post("/invite/{token}/accept-nda", response_model=AcceptNdaResponse)
def accept_invite_nda(
    token: str,
    payload: AcceptNdaRequest,
    db: Annotated[Session, Depends(get_db)],
) -> AcceptNdaResponse:
    invite = _validate_invite(db, token)
    if not payload.accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="NDA must be accepted to proceed",
        )

    now = datetime.now(UTC)
    invite.nda_accepted_at = now
    invite.nda_signer_name = payload.signer_name
    db.add(invite)
    db.commit()
    return AcceptNdaResponse(nda_accepted=True, nda_accepted_at=now)


@router.get("/invite/{token}", response_model=ReaderScriptResponse)
def read_via_invite(
    token: str, db: Annotated[Session, Depends(get_db)]
) -> ReaderScriptResponse:
    invite = _validate_invite(db, token)
    if invite.require_nda and invite.nda_accepted_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="NDA acceptance required before reading",
        )

    project = db.query(Project).filter(Project.id == invite.project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    draft = _get_latest_draft(db, project.id)
    all_scenes = _get_renderable_scenes(draft)

    # Record initial/refresh read event
    event = (
        db.query(ReadEvent)
        .filter(ReadEvent.invite_id == invite.id, ReadEvent.draft_id == draft.id)
        .first()
    )
    if event is None:
        event = ReadEvent(
            project_id=project.id,
            draft_id=draft.id,
            invite_id=invite.id,
            recipient_email=invite.recipient_email,
            max_scene_reached=1,
            duration_seconds=0,
        )
        db.add(event)
    else:
        event.last_read_at = datetime.now(UTC)
        db.add(event)
    db.commit()

    return ReaderScriptResponse(
        project_id=project.id,
        project_title=project.title,
        draft_id=draft.id,
        version_number=draft.version_number,
        version_label=draft.version_label,
        is_teaser=False,
        total_scenes=len(all_scenes),
        scenes=all_scenes,
        watermark=_build_watermark(invite.recipient_name, invite.recipient_email),
    )


@router.post("/invite/{token}/telemetry")
def log_invite_telemetry(
    token: str,
    payload: TelemetryLogRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    invite = _validate_invite(db, token)
    if invite.require_nda and invite.nda_accepted_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="NDA acceptance required",
        )

    draft = _get_latest_draft(db, invite.project_id)
    event = (
        db.query(ReadEvent)
        .filter(ReadEvent.invite_id == invite.id, ReadEvent.draft_id == draft.id)
        .first()
    )
    if event is None:
        event = ReadEvent(
            project_id=invite.project_id,
            draft_id=draft.id,
            invite_id=invite.id,
            recipient_email=invite.recipient_email,
            max_scene_reached=payload.max_scene_reached,
            duration_seconds=payload.duration_seconds,
        )
    else:
        event.max_scene_reached = max(event.max_scene_reached, payload.max_scene_reached)
        event.duration_seconds = max(event.duration_seconds, payload.duration_seconds)
        event.last_read_at = datetime.now(UTC)

    db.add(event)
    db.commit()
    return {"status": "recorded"}


@router.get("/subscribed/{project_id}", response_model=ReaderScriptResponse)
def read_as_subscriber(
    project_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ReaderScriptResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    sub_row = (
        db.query(Subscription, SubscriptionTier)
        .join(SubscriptionTier, Subscription.tier_id == SubscriptionTier.id)
        .filter(
            Subscription.follower_id == current_user.id,
            Subscription.writer_id == project.writer_id,
            Subscription.status == "active",
        )
        .order_by(SubscriptionTier.price_cents.desc())
        .first()
    )
    if sub_row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active subscription required",
        )

    _sub, tier = sub_row
    draft = _get_latest_draft(db, project.id)
    all_scenes = _get_renderable_scenes(draft)
    permitted_scenes = all_scenes[: tier.scene_limit] if tier.scene_limit is not None else all_scenes

    display_name = current_user.profile.display_name if current_user.profile else current_user.email
    return ReaderScriptResponse(
        project_id=project.id,
        project_title=project.title,
        draft_id=draft.id,
        version_number=draft.version_number,
        version_label=draft.version_label,
        is_teaser=tier.scene_limit is not None and tier.scene_limit < len(all_scenes),
        total_scenes=len(all_scenes),
        scenes=permitted_scenes,
        watermark=_build_watermark(display_name, current_user.email),
    )
