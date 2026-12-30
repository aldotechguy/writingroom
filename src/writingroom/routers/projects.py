import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from writingroom.db import get_db
from writingroom.deps import require_role
from writingroom.models import Draft, Project, User, UserRole
from writingroom.schemas import (
    DraftDiffResponse,
    DraftResponse,
    ProjectCreateRequest,
    ProjectResponse,
)
from writingroom.script_engine import ScriptParseError, diff_scripts, parse_fdx, parse_fountain
from writingroom.storage import storage_backend

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])

_require_writer = require_role(UserRole.WRITER)


def _get_owned_project(db: Session, project_id: uuid.UUID, writer_id: uuid.UUID) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if project.writer_id != writer_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not project owner")
    return project


def _to_draft_response(draft: Draft) -> DraftResponse:
    summary = draft.diff_from_prev.get("summary") if draft.diff_from_prev else None
    return DraftResponse(
        id=draft.id,
        project_id=draft.project_id,
        version_number=draft.version_number,
        version_label=draft.version_label,
        notes=draft.notes,
        source_format=draft.source_format,
        scene_count=draft.scene_count,
        diff_summary=summary,
        created_at=draft.created_at,
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectResponse:
    project = Project(
        writer_id=writer.id,
        title=payload.title,
        logline=payload.logline,
        genre=payload.genre,
        teaser_scene_count=payload.teaser_scene_count,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.get("/mine", response_model=list[ProjectResponse])
def list_my_projects(
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ProjectResponse]:
    projects = (
        db.query(Project)
        .filter(Project.writer_id == writer.id)
        .order_by(Project.created_at.desc())
        .all()
    )
    return [ProjectResponse.model_validate(p) for p in projects]


@router.post(
    "/{project_id}/drafts",
    response_model=DraftResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_draft(
    project_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
    version_label: Annotated[str, Form(...)],
    notes: Annotated[str | None, Form()] = None,
) -> DraftResponse:
    project = _get_owned_project(db, project_id, writer.id)

    filename = (file.filename or "").lower()
    raw_bytes = await file.read()
    try:
        text_content = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Script file must be UTF-8 encoded",
        ) from exc

    try:
        if filename.endswith(".fdx"):
            source_format = "fdx"
            parsed = parse_fdx(text_content)
        elif filename.endswith((".fountain", ".txt")):
            source_format = "fountain"
            parsed = parse_fountain(text_content)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported script format. Upload .fountain or .fdx",
            )
    except ScriptParseError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    prev_draft = (
        db.query(Draft)
        .filter(Draft.project_id == project.id)
        .order_by(Draft.version_number.desc())
        .first()
    )
    version_number = 1 if prev_draft is None else prev_draft.version_number + 1
    diff_data = diff_scripts(prev_draft.parsed_content, parsed) if prev_draft else None

    draft_id = uuid.uuid4()
    storage_key = f"projects/{project.id}/drafts/{draft_id}.{source_format}"
    storage_backend.put_object(storage_key, raw_bytes)

    draft = Draft(
        id=draft_id,
        project_id=project.id,
        version_number=version_number,
        version_label=version_label,
        notes=notes,
        source_format=source_format,
        storage_key=storage_key,
        parsed_content=parsed,
        diff_from_prev=diff_data,
        scene_count=len(parsed["scenes"]),
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return _to_draft_response(draft)


@router.get("/{project_id}/drafts", response_model=list[DraftResponse])
def list_project_drafts(
    project_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DraftResponse]:
    project = _get_owned_project(db, project_id, writer.id)
    drafts = (
        db.query(Draft)
        .filter(Draft.project_id == project.id)
        .order_by(Draft.version_number.asc())
        .all()
    )
    return [_to_draft_response(d) for d in drafts]


@router.get("/{project_id}/drafts/{draft_id}/diff", response_model=DraftDiffResponse)
def get_draft_diff(
    project_id: uuid.UUID,
    draft_id: uuid.UUID,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> DraftDiffResponse:
    project = _get_owned_project(db, project_id, writer.id)
    draft = (
        db.query(Draft)
        .filter(Draft.id == draft_id, Draft.project_id == project.id)
        .first()
    )
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")
    if draft.diff_from_prev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No previous draft to diff against",
        )
    return DraftDiffResponse(
        draft_id=draft.id,
        version_number=draft.version_number,
        version_label=draft.version_label,
        summary=draft.diff_from_prev["summary"],
        scenes=draft.diff_from_prev["scenes"],
    )
