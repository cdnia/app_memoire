"""
Students router: REST endpoints under /api/students.

Each path operation delegates to the store layer (app.store) and
forwards a per-request SQLAlchemy session obtained via FastAPI's
dependency injection (Depends(get_db)). Business exceptions raised
by the store (StudentNotFoundError, EmailAlreadyExistsError) bubble
up and are translated to HTTP responses by the global handlers
registered in app.main. This keeps router code narrow and focused
on request/response plumbing.

The session is created at the start of each HTTP request, yielded
to the path operation, and closed in the get_db generator's finally
block. Connection pooling (pool_size=10, max_overflow=20) is handled
by SQLAlchemy on the engine in app.database.
"""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app import store
from app.database import get_db
from app.schemas.student import (
    Cohort,
    StudentCreate,
    StudentRead,
    StudentUpdate,
)

router = APIRouter(prefix="/api/students", tags=["Students"])


@router.get("", response_model=list[StudentRead])
def list_students(
    cohort: Cohort | None = None,
    enrollment_year: int | None = None,
    limit: int | None = None,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> list[dict]:
    """List students with optional filters and SQL-like pagination."""
    return store.list_students(
        db,
        cohort=cohort,
        enrollment_year=enrollment_year,
        limit=limit,
        offset=offset,
    )


@router.get("/{student_id}", response_model=StudentRead)
def get_student(student_id: int, db: Session = Depends(get_db)) -> dict:
    """Return a single student. 404 if the id is unknown."""
    return store.get_student(db, student_id)


@router.post(
    "",
    response_model=StudentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
) -> dict:
    """Create a new student. 409 on email collision."""
    return store.create_student(db, **payload.model_dump())


@router.put("/{student_id}", response_model=StudentRead)
def update_student(
    student_id: int,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
) -> dict:
    """
    Apply a partial update to a student. Fields left out of the
    payload keep their previous value. 404 if the id is unknown,
    409 if the new email collides with another student.
    """
    return store.update_student(
        db,
        student_id,
        **payload.model_dump(exclude_none=True),
    )


@router.delete("/{student_id}")
def delete_student(student_id: int, db: Session = Depends(get_db)) -> dict:
    """
    Remove a student and cascade-delete their grades. The response
    body reports how many grades were cascaded, which is handy for
    client-side confirmation dialogs. 404 if the id is unknown.
    """
    cascaded = store.delete_student(db, student_id)
    return {"deleted": student_id, "cascaded_grades": cascaded}