"""
Subjects router: REST endpoints under /api/subjects.

Mirrors the layout of app.routers.students: each path operation
delegates to the store layer with a per-request SQLAlchemy session
injected via Depends(get_db). Business exceptions
(SubjectNotFoundError, SubjectCodeAlreadyExistsError) bubble up and
are translated to HTTP responses by the global handlers registered
in app.main.

Subjects carry no foreign key of their own and require no pagination:
the full LICENCE catalog fits in 48 rows. The only available query
filter is the semester number (1 through 6).
"""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app import store
from app.database import get_db
from app.schemas.subject import (
    SubjectCreate,
    SubjectRead,
    SubjectUpdate,
)

router = APIRouter(prefix="/api/subjects", tags=["Subjects"])


@router.get("", response_model=list[SubjectRead])
def list_subjects(
    semester: int | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    """List subjects, optionally narrowed to one semester."""
    return store.list_subjects(db, semester=semester)


@router.get("/{subject_id}", response_model=SubjectRead)
def get_subject(subject_id: int, db: Session = Depends(get_db)) -> dict:
    """Return a single subject. 404 if the id is unknown."""
    return store.get_subject(db, subject_id)


@router.post(
    "",
    response_model=SubjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_subject(
    payload: SubjectCreate,
    db: Session = Depends(get_db),
) -> dict:
    """Create a new subject. 409 on code collision."""
    return store.create_subject(db, **payload.model_dump())


@router.put("/{subject_id}", response_model=SubjectRead)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    db: Session = Depends(get_db),
) -> dict:
    """
    Apply a partial update to a subject. Fields left out of the
    payload keep their previous value. 404 if the id is unknown,
    409 if the new code collides with another subject.
    """
    return store.update_subject(
        db,
        subject_id,
        **payload.model_dump(exclude_none=True),
    )


@router.delete("/{subject_id}")
def delete_subject(subject_id: int, db: Session = Depends(get_db)) -> dict:
    """
    Remove a subject and cascade-delete every grade attached to it.
    The response body reports how many grades were cascaded, which
    is useful for the client-side confirmation UI. 404 if the id is
    unknown.
    """
    cascaded = store.delete_subject(db, subject_id)
    return {"deleted": subject_id, "cascaded_grades": cascaded}