from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from writingroom.db import get_db
from writingroom.deps import get_current_user, require_role
from writingroom.models import Profile, User, UserRole
from writingroom.schemas import (
    ProfileUpdateRequest,
    PublicWriterProfileResponse,
    UserResponse,
)

router = APIRouter(tags=["profiles"])


@router.get("/api/v1/writers/{handle}", response_model=PublicWriterProfileResponse)
def get_public_writer_profile(
    handle: str, db: Annotated[Session, Depends(get_db)]
) -> PublicWriterProfileResponse:
    profile = (
        db.query(Profile)
        .options(joinedload(Profile.user))
        .filter(Profile.handle == handle.lower())
        .first()
    )
    if profile is None or profile.user.role != UserRole.WRITER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Writer not found")

    return PublicWriterProfileResponse(
        handle=profile.handle,
        display_name=profile.display_name,
        bio=profile.bio,
    )


@router.patch("/api/v1/profiles/me", response_model=UserResponse)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    profile = current_user.profile
    if payload.handle is not None:
        normalized = payload.handle.lower()
        existing = (
            db.query(Profile)
            .filter(Profile.handle == normalized, Profile.user_id != current_user.id)
            .first()
        )
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Handle already taken")
        profile.handle = normalized

    if payload.display_name is not None:
        profile.display_name = payload.display_name
    if payload.bio is not None:
        profile.bio = payload.bio

    db.add(profile)
    db.commit()
    db.refresh(current_user)
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        role=current_user.role,
        handle=profile.handle,
        display_name=profile.display_name,
        bio=profile.bio,
    )


_require_writer = require_role(UserRole.WRITER)


@router.get("/api/v1/writer-studio/ping")
def writer_studio_ping(
    _writer: Annotated[User, Depends(_require_writer)],
) -> dict[str, str]:
    return {"status": "ok"}
