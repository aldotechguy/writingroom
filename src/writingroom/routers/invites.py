import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from writingroom.db import get_db
from writingroom.deps import require_role
from writingroom.models import ProducerInvite, Project, ReadEvent, User, UserRole
from writingroom.schemas import (
    InviteCreateRequest,
    InviteCreateResponse,
    InviteSummaryResponse,
    TelemetryEventResponse,
)

router = APIRouter(prefix="/api/v1/projects", tags=["invites"])

_require_writer = require_role(UserRole.WRITER)


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_owned_project(db: Session, project_id: uuid.UUID, writer_id: uuid.UUID) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if project.writer_id != writer_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not project owner")
    return project


@router.post(
    "/{project_id}/invites",
    response_model=InviteCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_producer_invite(
    project_id: uuid.UUID,
    payload: InviteCreateRequest,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> InviteCreateResponse:
    project = _get_owned_project(db, project_id, writer.id)

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=payload.expires_in_hours)

    invite = ProducerInvite(
        project_id=project.id,
        created_by=writer.id,
        recipient_email=payload.recipient_email.lower(),
        recipient_name=payload.recipient_name,
        token_hash=hash_invite_token(raw_token),
        require_nda=payload.require_nda,
        expires_at=expires_at,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)

    return InviteCreateResponse(
        id=invite.id,
        project_id=invite.project_id,
        recipient_email=invite.recipient_email,
        recipient_name=invite.recipient_name,
        token=raw_token,
        expires_at=invite.expires_at,
        require_nda=invite.require_nda,
        is_revoked=invite.is_revoked,
        created_at=invite.created_at,
    )


@router.get("/{project_id}/invites", response_model=list[InviteSummaryResponse])
def list_project_invites(
    project_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> list[InviteSummaryResponse]:
    project = _get_owned_project(db, project_id, writer.id)
    invites = (
        db.query(ProducerInvite)
        .filter(ProducerInvite.project_id == project.id)
        .order_by(ProducerInvite.created_at.desc())
        .all()
    )
    return [InviteSummaryResponse.model_validate(inv) for inv in invites]


@router.post("/{project_id}/invites/{invite_id}/revoke", response_model=InviteSummaryResponse)
def revoke_producer_invite(
    project_id: uuid.UUID,
    invite_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> InviteSummaryResponse:
    project = _get_owned_project(db, project_id, writer.id)
    invite = (
        db.query(ProducerInvite)
        .filter(ProducerInvite.id == invite_id, ProducerInvite.project_id == project.id)
        .first()
    )
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")

    invite.is_revoked = True
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return InviteSummaryResponse.model_validate(invite)


@router.get("/{project_id}/telemetry", response_model=list[TelemetryEventResponse])
def get_project_telemetry(
    project_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> list[TelemetryEventResponse]:
    project = _get_owned_project(db, project_id, writer.id)
    rows = (
        db.query(ReadEvent, ProducerInvite)
        .outerjoin(ProducerInvite, ReadEvent.invite_id == ProducerInvite.id)
        .filter(ReadEvent.project_id == project.id)
        .order_by(ReadEvent.last_read_at.desc())
        .all()
    )
    return [
        TelemetryEventResponse(
            id=event.id,
            draft_id=event.draft_id,
            invite_id=event.invite_id,
            recipient_email=event.recipient_email,
            recipient_name=invite.recipient_name if invite else None,
            max_scene_reached=event.max_scene_reached,
            duration_seconds=event.duration_seconds,
            last_read_at=event.last_read_at,
        )
        for event, invite in rows
    ]
