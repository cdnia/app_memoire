"""
Students router: REST endpoints under /api/students.

Each path operation delegates to the in-memory store (app.store)
without any imperative error handling of its own. Business
exceptions raised by the store (StudentNotFoundError,
EmailAlreadyExistsError) bubble up and are translated to HTTP
responses by the global handlers registered in app.main. This
keeps router code narrow and focused on request/response plumbing.
"""
from fastapi import APIRouter, status

from app import store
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
) -> list[dict]:
    """List students with optional filters and SQL-like pagination."""
    return store.list_students(
        cohort=cohort,
        enrollment_year=enrollment_year,
        limit=limit,
        offset=offset,
    )


@router.get("/{student_id}", response_model=StudentRead)
def get_student(student_id: int) -> dict:
    """Return a single student. 404 if the id is unknown."""
    return store.get_student(student_id)


@router.post(
    "",
    response_model=StudentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_student(payload: StudentCreate) -> dict:
    """Create a new student. 409 on email collision."""
    return store.create_student(**payload.model_dump())


@router.put("/{student_id}", response_model=StudentRead)
def update_student(student_id: int, payload: StudentUpdate) -> dict:
    """
    Apply a partial update to a student. Fields left out of the
    payload keep their previous value. 404 if the id is unknown,
    409 if the new email collides with another student.
    """
    return store.update_student(
        student_id,
        **payload.model_dump(exclude_none=True),
    )


@router.delete("/{student_id}")
def delete_student(student_id: int) -> dict:
    """
    Remove a student and cascade-delete their grades. The response
    body reports how many grades were cascaded, which is handy for
    client-side confirmation dialogs. 404 if the id is unknown.
    """
    cascaded = store.delete_student(student_id)
    return {"deleted": student_id, "cascaded_grades": cascaded}