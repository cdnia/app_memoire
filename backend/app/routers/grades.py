"""
Grades router: REST endpoints under /api/grades.

Follows the same declarative pattern as the students and subjects
routers: each path operation forwards a per-request SQLAlchemy
session to the store layer via Depends(get_db). Grades sit at the
junction of students and subjects: foreign-key checks and
composite-uniqueness constraints are handled by the store and
surface as typed exceptions, which the global handlers in app.main
translate to HTTP status codes (404 for missing FK or unknown id,
409 for duplicate grade).

The PUT handler is deliberately narrow: only the score is
modifiable, per the GradeUpdate schema. Changing the student,
subject or academic year of a recorded grade has no business
meaning; the caller is expected to delete and recreate instead.

Unlike students and subjects, deleting a grade does not cascade
anywhere: grades are the leaves of the data model. The DELETE
response body is therefore a minimal acknowledgement.
"""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app import store
from app.database import get_db
from app.schemas.grade import (
    GradeCreate,
    GradeRead,
    GradeUpdate,
)

router = APIRouter(prefix="/api/grades", tags=["Grades"])


@router.get("", response_model=list[GradeRead])
def list_grades(
    student_id: int | None = None,
    subject_id: int | None = None,
    academic_year: int | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    """List grades, optionally filtered on any subset of the three
    dimensions: student, subject, academic year."""
    return store.list_grades(
        db,
        student_id=student_id,
        subject_id=subject_id,
        academic_year=academic_year,
    )


@router.get("/{grade_id}", response_model=GradeRead)
def get_grade(grade_id: int, db: Session = Depends(get_db)) -> dict:
    """Return a single grade. 404 if the id is unknown."""
    return store.get_grade(db, grade_id)


@router.post(
    "",
    response_model=GradeRead,
    status_code=status.HTTP_201_CREATED,
)
def create_grade(
    payload: GradeCreate,
    db: Session = Depends(get_db),
) -> dict:
    """
    Create a new grade. Three error paths are possible:

      - 404 if the referenced student_id does not exist
      - 404 if the referenced subject_id does not exist
      - 409 if the composite (student_id, subject_id, academic_year)
        already has a recorded grade

    The FK checks run before the uniqueness check, mirroring the
    order PostgreSQL would apply through its FOREIGN KEY and
    UNIQUE composite constraints.
    """
    return store.create_grade(db, **payload.model_dump())


@router.put("/{grade_id}", response_model=GradeRead)
def update_grade(
    grade_id: int,
    payload: GradeUpdate,
    db: Session = Depends(get_db),
) -> dict:
    """
    Apply a partial update to a grade. In practice only the score
    can be modified: GradeUpdate exposes no other writable field.
    404 if the id is unknown.
    """
    return store.update_grade(
        db,
        grade_id,
        **payload.model_dump(exclude_none=True),
    )


@router.delete("/{grade_id}")
def delete_grade(grade_id: int, db: Session = Depends(get_db)) -> dict:
    """
    Remove a grade. No cascade since grades are leaves of the
    data model. 404 if the id is unknown.
    """
    store.delete_grade(db, grade_id)
    return {"deleted": grade_id}