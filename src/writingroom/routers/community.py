import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from writingroom.db import get_db
from writingroom.deps import get_current_user, require_role
from writingroom.models import DevLog, Notification, Project, Subscription, User, UserRole
from writingroom.schemas import DevLogCreateRequest, DevLogResponse, NotificationResponse

router = APIRouter(tags=["community"])

_require_writer = require_role(UserRole.WRITER)


@router.post(
    "/api/v1/projects/{project_id}/devlogs",
    response_model=DevLogResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_devlog(
    project_id: uuid.UUID,
    payload: DevLogCreateRequest,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> DevLogResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if project.writer_id != writer.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not project owner")

    devlog = DevLog(
        project_id=project.id,
        writer_id=writer.id,
        title=payload.title,
        body=payload.body,
    )
    db.add(devlog)

    active_subs = (
        db.query(Subscription)
        .filter(Subscription.writer_id == writer.id, Subscription.status == "active")
        .all()
    )
    notified_users: set[uuid.UUID] = set()
    for sub in active_subs:
        if sub.follower_id not in notified_users:
            notified_users.add(sub.follower_id)
            db.add(
                Notification(
                    user_id=sub.follower_id,
                    project_id=project.id,
                    message=f"New update on {project.title}: {payload.title}",
                )
            )

    db.commit()
    db.refresh(devlog)
    return DevLogResponse.model_validate(devlog)


@router.get("/api/v1/projects/{project_id}/devlogs", response_model=list[DevLogResponse])
def list_project_devlogs(
    project_id: uuid.UUID, db: Annotated[Session, Depends(get_db)]
) -> list[DevLogResponse]:
    logs = (
        db.query(DevLog)
        .filter(DevLog.project_id == project_id)
        .order_by(DevLog.created_at.desc())
        .all()
    )
    return [DevLogResponse.model_validate(log) for log in logs]


@router.get("/api/v1/notifications/mine", response_model=list[NotificationResponse])
def list_my_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[NotificationResponse]:
    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return [NotificationResponse.model_validate(n) for n in notifications]
