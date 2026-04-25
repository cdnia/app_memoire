"""
Compute router: REST endpoints under /api/compute.

Unlike the CRUD routers (students, subjects, grades), compute
carries real application logic: three promotion-scoped statistics
endpoints and a configurable CPU-load loop that drives the
horizontal scaling experiments described in chapter 3 of the
thesis. The cpu_load_factor parameter is the single lever that
lets k6 scripts adjust CPU pressure across the four load scenarios
(L1 through L4) without touching the Kubernetes manifests.

Endpoints:
  - POST /api/compute/promo-average     arithmetic mean of every
                                         grade in the promotion
  - POST /api/compute/promo-statistics  mean, median, stddev,
                                         quartiles, P90
  - POST /api/compute/promo-ranking     per-student averages sorted
                                         descending

All three take a PromoQuery payload (cohort, enrollment_year,
cpu_load_factor) and raise HTTP 422 when the promotion is empty,
so the frontend can surface a dedicated "no data" state without
ambiguity.

HTTP method choice: POST rather than GET. The body carries a
structured payload, and the cpu_load_factor explicitly makes the
call expensive with observable side effects (wall-clock time,
CPU cycles). GET would violate its convention of cheap idempotent
reads and would also let HTTP caches unhelpfully short-circuit
the load the experiment is designed to generate.

Database access pattern: each endpoint receives a per-request
SQLAlchemy session via Depends(get_db) and forwards it to
store.list_grades_for_promotion / list_students_by_promotion.
Statistical work itself stays in this module and is performed on
the dict shapes returned by the store, not on ORM objects, so
that the contract with the store layer remains stable.
"""
import statistics

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import store
from app.database import get_db
from app.schemas.compute import (
    PromoAverageResponse,
    PromoQuery,
    PromoRankingResponse,
    PromoStatisticsResponse,
    RankingEntry,
)

router = APIRouter(prefix="/api/compute", tags=["Compute"])


# ---------------------------------------------------------------------------
# Shared CPU-load helper
# ---------------------------------------------------------------------------

def _burn_cpu(factor: int) -> None:
    """
    Spin on a synthetic arithmetic loop to consume real CPU time.

    The inner expression (dummy * 1.0000001) % 1e9 is chosen so
    that the Python interpreter cannot constant-fold it, which
    guarantees the loop performs actual floating-point work on
    every iteration. Using time.sleep would release the GIL and
    register zero CPU utilisation in Prometheus, defeating the
    whole point of the scaling experiments.

    The multiplier of 100_000 is calibrated so that factor=1
    costs roughly 10ms on a modern laptop-class CPU and factor
    =1000 costs roughly 10s. The relationship is linear, so k6
    scripts can predict worst-case response time without
    profiling first.
    """
    dummy = 1.0
    for _ in range(factor * 100_000):
        dummy = (dummy * 1.0000001) % 1e9


def _require_non_empty(grades: list[dict], payload: PromoQuery) -> None:
    """
    Raise HTTP 422 if the promotion has no grades attached. This
    is a deliberate choice to surface empty-promotion requests as
    errors rather than returning a zero-filled response, since
    zero-filled responses would collide with the legitimate
    'every student scored 0' edge case and force frontend callers
    to inspect student_count before trusting the statistics.
    """
    if not grades:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"promotion (cohort={payload.cohort}, "
                f"enrollment_year={payload.enrollment_year}) "
                f"has no grades on record"
            ),
        )


# ---------------------------------------------------------------------------
# Endpoint 1: arithmetic mean
# ---------------------------------------------------------------------------

@router.post("/promo-average", response_model=PromoAverageResponse)
def compute_promo_average(
    payload: PromoQuery,
    db: Session = Depends(get_db),
) -> PromoAverageResponse:
    """
    Return the arithmetic mean of every recorded grade for the
    promotion. Lightest of the three endpoints in terms of pure
    aggregation work; the real cost is driven by cpu_load_factor.
    422 if the promotion has no grades.
    """
    _burn_cpu(payload.cpu_load_factor)

    grades = store.list_grades_for_promotion(
        db, payload.cohort, payload.enrollment_year
    )
    _require_non_empty(grades, payload)

    student_count = len(store.list_students_by_promotion(
        db, payload.cohort, payload.enrollment_year
    ))
    average = statistics.mean(g["score"] for g in grades)

    return PromoAverageResponse(
        cohort=payload.cohort,
        enrollment_year=payload.enrollment_year,
        student_count=student_count,
        average=round(average, 2),
    )


# ---------------------------------------------------------------------------
# Endpoint 2: full statistical summary
# ---------------------------------------------------------------------------

@router.post("/promo-statistics", response_model=PromoStatisticsResponse)
def compute_promo_statistics(
    payload: PromoQuery,
    db: Session = Depends(get_db),
) -> PromoStatisticsResponse:
    """
    Return a full statistical summary: mean, median, sample
    standard deviation, min, max, P25, P75, P90. Uses the
    standard-library statistics module, so no external dependency
    is added to requirements.txt. 422 if the promotion has no
    grades.
    """
    _burn_cpu(payload.cpu_load_factor)

    grades = store.list_grades_for_promotion(
        db, payload.cohort, payload.enrollment_year
    )
    _require_non_empty(grades, payload)

    scores = [g["score"] for g in grades]
    student_count = len(store.list_students_by_promotion(
        db, payload.cohort, payload.enrollment_year
    ))

    # quantiles(n=100) returns 99 cut points; indices 24, 74 and
    # 89 correspond to the 25th, 75th and 90th percentiles.
    percentiles = statistics.quantiles(scores, n=100)

    return PromoStatisticsResponse(
        cohort=payload.cohort,
        enrollment_year=payload.enrollment_year,
        student_count=student_count,
        grade_count=len(scores),
        average=round(statistics.mean(scores), 2),
        median=round(statistics.median(scores), 2),
        stddev=round(statistics.stdev(scores), 2) if len(scores) > 1 else 0.0,
        min=min(scores),
        max=max(scores),
        p25=round(percentiles[24], 2),
        p75=round(percentiles[74], 2),
        p90=round(percentiles[89], 2),
    )


# ---------------------------------------------------------------------------
# Endpoint 3: per-student ranking
# ---------------------------------------------------------------------------

@router.post("/promo-ranking", response_model=PromoRankingResponse)
def compute_promo_ranking(
    payload: PromoQuery,
    db: Session = Depends(get_db),
) -> PromoRankingResponse:
    """
    Return the list of students of the promotion, sorted by
    individual average in descending order. This is the heaviest
    of the three endpoints: it joins students and grades, groups
    per student, computes per-student means, and sorts the
    result. Typically used as the workload of choice when the
    scaling experiments need sustained CPU pressure. 422 if the
    promotion has no grades.
    """
    _burn_cpu(payload.cpu_load_factor)

    students = store.list_students_by_promotion(
        db, payload.cohort, payload.enrollment_year
    )
    grades = store.list_grades_for_promotion(
        db, payload.cohort, payload.enrollment_year
    )
    _require_non_empty(grades, payload)

    # Group grades by student_id, compute per-student average.
    per_student_scores: dict[int, list[float]] = {}
    for g in grades:
        per_student_scores.setdefault(g["student_id"], []).append(g["score"])

    ranking_rows: list[tuple[int, float]] = [
        (student_id, statistics.mean(scores))
        for student_id, scores in per_student_scores.items()
    ]
    ranking_rows.sort(key=lambda row: row[1], reverse=True)

    # Lookup map so we can attach first_name and last_name without
    # re-scanning the students list on every iteration.
    students_by_id = {s["id"]: s for s in students}

    ranking = [
        RankingEntry(
            rank=position,
            student_id=student_id,
            first_name=students_by_id[student_id]["first_name"],
            last_name=students_by_id[student_id]["last_name"],
            average=round(avg, 2),
        )
        for position, (student_id, avg) in enumerate(ranking_rows, start=1)
    ]

    return PromoRankingResponse(
        cohort=payload.cohort,
        enrollment_year=payload.enrollment_year,
        student_count=len(students),
        ranking=ranking,
    )