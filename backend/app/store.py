"""
In-memory store for the FastAPI backend (transient implementation).

This module is the single source of truth for STUDENTS, SUBJECTS and
GRADES during chapter 3 steps 1 and 2 of the thesis (backend and
frontend development on a pure Python stack, without PostgreSQL).
It will be replaced by a SQLAlchemy-backed implementation at step 3;
router call sites are designed to stay identical across that
transition.

Design choices
--------------

Service-layer surface: this module exposes functions
(get_student, create_student, list_grades_for_promotion, ...)
rather than raw dicts or Pydantic schemas. Routers import from here
and never touch the internal dicts directly. When the backend moves
to SQLAlchemy, only the body of each function changes; signatures
and exceptions stay the same, and the routers need no rewrite.

Deterministic seed: a dedicated random.Random(42) instance is used
rather than random.seed(42) on the module-global generator. Mutating
the global state of the random module would leak into any third
party that happens to rely on random.* (session cookies, token
generators, etc.). Isolating the PRNG in a private instance is the
approach recommended by the Python documentation for reproducible
scientific code.

Integer primary keys: itertools.count(start=1) mirrors the behaviour
of a PostgreSQL SERIAL column and keeps ids aligned with what the
ORM will generate at step 3. curl smoke tests that hardcode
/api/students/1 will keep working after the migration.

Business exceptions: domain errors (unknown id, unique constraint
violation) are raised as typed exceptions so routers can map them
to the right HTTP status (404, 409) without parsing error strings.

Volumes: the seed generates approximately 50 students, 50 subjects
and 500 grades. These are the reduced figures agreed upon for the
in-memory phase; the real prototype targets 5000 students and
100000 grades once PostgreSQL is wired in (chapter 3 step 1).
"""
from __future__ import annotations

import itertools
import random
import unicodedata
from datetime import datetime, timezone
from typing import Literal

# ---------------------------------------------------------------------------
# Business exceptions
# ---------------------------------------------------------------------------
# Each router that consumes the store catches these and maps them to the
# appropriate HTTP status. Keeping them typed (rather than ValueError with
# a message) lets the router dispatch on isinstance() and gives tests a
# stable hook for assertions.

class StoreError(Exception):
    """Base class for all store-level business errors."""


class StudentNotFoundError(StoreError):
    """Raised by get_student/update_student/delete_student on unknown id."""


class SubjectNotFoundError(StoreError):
    """Raised by get_subject/update_subject/delete_subject on unknown id."""


class GradeNotFoundError(StoreError):
    """Raised by get_grade/update_grade/delete_grade on unknown id."""


class EmailAlreadyExistsError(StoreError):
    """Raised by create_student/update_student on email collision."""


class SubjectCodeAlreadyExistsError(StoreError):
    """Raised by create_subject/update_subject on code collision."""


class DuplicateGradeError(StoreError):
    """
    Raised by create_grade when a (student_id, subject_id, academic_year)
    tuple already exists. This mirrors the UNIQUE composite index that
    will be declared on the grades table in PostgreSQL at step 3.
    """


# ---------------------------------------------------------------------------
# Reference constants
# ---------------------------------------------------------------------------

SEED: int = 42

Cohort = Literal["L1", "L2", "L3"]
COHORTS: tuple[Cohort, ...] = ("L1", "L2", "L3")

# Subjects follow a LICENCE curriculum: six semesters, roughly eight
# subjects per semester. The codes follow the INFO-S<semester>-<nn>
# convention used at U-JKZ.
SUBJECT_CATALOG: tuple[tuple[str, str, int], ...] = (
    # (code, name, semester)
    ("INFO-S1-01", "Algorithmique et programmation 1", 1),
    ("INFO-S1-02", "Mathématiques discrètes", 1),
    ("INFO-S1-03", "Architecture des ordinateurs", 1),
    ("INFO-S1-04", "Anglais technique 1", 1),
    ("INFO-S1-05", "Expression et communication 1", 1),
    ("INFO-S1-06", "Analyse 1", 1),
    ("INFO-S1-07", "Algèbre linéaire 1", 1),
    ("INFO-S1-08", "Introduction aux systèmes d'exploitation", 1),

    ("INFO-S2-01", "Algorithmique et programmation 2", 2),
    ("INFO-S2-02", "Structures de données", 2),
    ("INFO-S2-03", "Systèmes logiques", 2),
    ("INFO-S2-04", "Probabilités et statistiques", 2),
    ("INFO-S2-05", "Analyse 2", 2),
    ("INFO-S2-06", "Bases de données 1", 2),
    ("INFO-S2-07", "Réseaux informatiques 1", 2),
    ("INFO-S2-08", "Anglais technique 2", 2),

    ("INFO-S3-01", "Programmation orientée objet", 3),
    ("INFO-S3-02", "Bases de données 2", 3),
    ("INFO-S3-03", "Systèmes d'exploitation", 3),
    ("INFO-S3-04", "Réseaux informatiques 2", 3),
    ("INFO-S3-05", "Génie logiciel", 3),
    ("INFO-S3-06", "Théorie des graphes", 3),
    ("INFO-S3-07", "Développement web 1", 3),
    ("INFO-S3-08", "Méthodes numériques", 3),

    ("INFO-S4-01", "Programmation fonctionnelle", 4),
    ("INFO-S4-02", "Compilation", 4),
    ("INFO-S4-03", "Intelligence artificielle 1", 4),
    ("INFO-S4-04", "Développement web 2", 4),
    ("INFO-S4-05", "Sécurité informatique", 4),
    ("INFO-S4-06", "Administration système", 4),
    ("INFO-S4-07", "Gestion de projet", 4),
    ("INFO-S4-08", "Analyse numérique", 4),

    ("INFO-S5-01", "Architectures distribuées", 5),
    ("INFO-S5-02", "Systèmes temps réel", 5),
    ("INFO-S5-03", "Intelligence artificielle 2", 5),
    ("INFO-S5-04", "Traitement d'images", 5),
    ("INFO-S5-05", "Cryptographie", 5),
    ("INFO-S5-06", "Développement mobile", 5),
    ("INFO-S5-07", "Conduite de projet logiciel", 5),
    ("INFO-S5-08", "Anglais technique 3", 5),

    ("INFO-S6-01", "Virtualisation et cloud", 6),
    ("INFO-S6-02", "Conteneurs et orchestration", 6),
    ("INFO-S6-03", "Observabilité et monitoring", 6),
    ("INFO-S6-04", "Big Data et analytique", 6),
    ("INFO-S6-05", "Apprentissage automatique", 6),
    ("INFO-S6-06", "Systèmes d'information d'entreprise", 6),
    ("INFO-S6-07", "Initiation à la recherche", 6),
    ("INFO-S6-08", "Stage de fin d'études", 6),
)
# Sanity check: 48 subjects (6 semesters × 8 subjects) targeting ~50.

# Burkinabè given names, cross-checked against public onomastics
# sources (NamSor, WorldNames, Forebears). The split by gender is
# informational only; the seed uses both lists uniformly.
MALE_GIVEN_NAMES: tuple[str, ...] = (
    "Adama", "Moussa", "Boureima", "Abdoulaye", "Hamidou",
    "Ousmane", "Souleymane", "Issa", "Amadou", "Saidou",
    "Ibrahim", "Seydou", "Daouda", "Zakaria", "Oumarou",
)
FEMALE_GIVEN_NAMES: tuple[str, ...] = (
    "Mariam", "Fatimata", "Aminata", "Awa", "Salamata",
    "Rasmata", "Haoua", "Alimata", "Bibata", "Fatoumata",
    "Aïssata", "Kadidia", "Safiatou", "Djamila", "Zalissa",
)
FAMILY_NAMES: tuple[str, ...] = (
    "Ouedraogo", "Sawadogo", "Kabore", "Traore", "Diallo",
    "Ouattara", "Dicko", "Zongo", "Sanou", "Savadogo",
    "Kiema", "Konate", "Compaore", "Tindano", "Nikiema",
)


# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------
# Private module-level dicts keyed by primary id. Access goes through the
# public functions below. The id generators are itertools.count instances
# starting at 1, mirroring PostgreSQL SERIAL semantics.

_students: dict[int, dict] = {}
_subjects: dict[int, dict] = {}
_grades: dict[int, dict] = {}

_student_id_gen = itertools.count(start=1)
_subject_id_gen = itertools.count(start=1)
_grade_id_gen = itertools.count(start=1)

# Dedicated PRNG instance for reproducible seeding. Declared at module
# level so it can be reused by any future helper that needs determinism,
# without leaking into random.* at the process level.
_rng = random.Random(SEED)


# ---------------------------------------------------------------------------
# Deterministic seeding
# ---------------------------------------------------------------------------
# The helpers below feed seed_data(). They are prefixed with underscore
# because they are implementation details of the seeding step, not part
# of the public store API consumed by routers.

def _strip_accents(value: str) -> str:
    """
    Return an ASCII-safe lowercase version of a given name or family name.

    Burkinabè first names such as "Aïssata" contain diacritics that are
    invalid in the local part of an email address. NFD normalisation
    decomposes each accented character into base+diacritic, then the
    ASCII encode-decode round trip drops the diacritics.
    """
    decomposed = unicodedata.normalize("NFD", value)
    ascii_bytes = decomposed.encode("ascii", "ignore")
    return ascii_bytes.decode("ascii").lower()


def _build_email(first_name: str, last_name: str, student_id: int) -> str:
    """
    Build an email address that is unique by construction.

    Including the student_id in the local part guarantees uniqueness
    without a retry loop, even if two students share the same
    first_name and last_name — which is statistically likely given
    the dominance of Ouedraogo/Sawadogo among Mossi surnames.
    """
    local = f"{_strip_accents(first_name)}.{_strip_accents(last_name)}{student_id}"
    return f"{local}@etu.u-jkz.bf"


def _assign_cohort_for_index(index: int) -> tuple[Cohort, int]:
    """
    Deterministically map a seeding index in [0, 49] to (cohort,
    enrollment_year). The split 17/17/16 keeps roughly one third of
    students per cohort while totalling exactly 50.
    """
    if index < 17:
        return "L1", 2024
    if index < 34:
        return "L2", 2023
    return "L3", 2022


def _accessible_subjects(cohort: Cohort) -> list[dict]:
    """
    Return the subjects a student of this cohort has already encountered
    in their curriculum. An L1 student has only attended semesters 1-2,
    an L2 has seen 1-4, an L3 has completed the full 1-6 range.
    """
    max_semester = {"L1": 2, "L2": 4, "L3": 6}[cohort]
    return [s for s in _subjects.values() if s["semester"] <= max_semester]


def _academic_year_for(enrollment_year: int, semester: int) -> int:
    """
    Map (enrollment_year, semester) to the calendar academic year when
    that course was actually taken. Two semesters are taken per year.

    Example: an L3 enrolled in 2022 takes semesters 1-2 in 2022, 3-4 in
    2023 and 5-6 in 2024.
    """
    return enrollment_year + (semester - 1) // 2


def seed_data() -> None:
    """
    Populate the three in-memory collections with a deterministic
    fixture suitable for chapter 3 step 1 smoke tests.

    Target volumes: 48 subjects (full LICENCE catalog), 50 students
    split 17/17/16 across L1/L2/L3, and 10 grades per student for a
    total of 500 grades.

    Idempotent: subsequent invocations are no-ops as long as at least
    one collection already holds data. This guard matters because
    uvicorn --reload re-imports the module on every file save, which
    would otherwise multiply the dataset.

    Determinism: all random draws go through the module-level _rng
    instance seeded with SEED=42. Running this function twice in two
    fresh Python processes yields exactly the same dataset, which is
    the property the thesis relies on for reproducible load tests.
    """
    if _students or _subjects or _grades:
        return

    now = datetime.now(timezone.utc)

    # --- Subjects: full catalog, inserted in declaration order ---
    for code, name, semester in SUBJECT_CATALOG:
        subject_id = next(_subject_id_gen)
        _subjects[subject_id] = {
            "id": subject_id,
            "code": code,
            "name": name,
            "semester": semester,
        }

    # --- Students: 50 entries, with deterministic cohort assignment ---
    for index in range(50):
        cohort, enrollment_year = _assign_cohort_for_index(index)

        # Pick gender uniformly to decide which given-name pool to sample.
        # The gender itself is not stored; only the resulting first_name.
        pool = MALE_GIVEN_NAMES if _rng.random() < 0.5 else FEMALE_GIVEN_NAMES
        first_name = _rng.choice(pool)
        last_name = _rng.choice(FAMILY_NAMES)

        student_id = next(_student_id_gen)
        _students[student_id] = {
            "id": student_id,
            "first_name": first_name,
            "last_name": last_name,
            "email": _build_email(first_name, last_name, student_id),
            "cohort": cohort,
            "enrollment_year": enrollment_year,
            "created_at": now,
        }

    # --- Grades: 10 per student, drawn from their accessible subjects ---
    # Scores follow a normal distribution clamped to [0, 20] and rounded
    # to half-points, which matches the precision used by lecturers.
    for student in _students.values():
        accessible = _accessible_subjects(student["cohort"])
        grade_count = min(10, len(accessible))
        selected = _rng.sample(accessible, grade_count)

        for subject in selected:
            academic_year = _academic_year_for(
                student["enrollment_year"], subject["semester"]
            )
            raw = _rng.gauss(mu=12.0, sigma=3.5)
            score = round(max(0.0, min(20.0, raw)) * 2) / 2

            grade_id = next(_grade_id_gen)
            _grades[grade_id] = {
                "id": grade_id,
                "student_id": student["id"],
                "subject_id": subject["id"],
                "academic_year": academic_year,
                "score": score,
                "recorded_at": now,
            }


# ---------------------------------------------------------------------------
# Public CRUD API
# ---------------------------------------------------------------------------
# All functions below form the contract consumed by routers. Signatures
# must stay stable when the backend migrates to SQLAlchemy at step 3:
# only the bodies will be rewritten to issue ORM queries.
#
# Conventions:
#   - get_X(id) raises XNotFoundError on miss (no None sentinel).
#   - list_X(...) returns a list (possibly empty) and never raises.
#   - create_X / update_X raise the relevant unique-constraint error.
#   - delete_X cascades manually to grades where it makes domain sense,
#     mirroring the ON DELETE CASCADE clauses planned in PostgreSQL.


def _delete_grades_where(predicate) -> int:
    """
    Remove every grade whose dict satisfies the predicate. Returns the
    number of grades actually removed. Used by delete_student and
    delete_subject to cascade dependent rows.
    """
    victim_ids = [gid for gid, g in _grades.items() if predicate(g)]
    for gid in victim_ids:
        del _grades[gid]
    return len(victim_ids)


# --- Students ---------------------------------------------------------------

def get_student(student_id: int) -> dict:
    """Return the student dict. Raises StudentNotFoundError if unknown."""
    student = _students.get(student_id)
    if student is None:
        raise StudentNotFoundError(f"student id={student_id} not found")
    return student


def list_students(
    *,
    cohort: Cohort | None = None,
    enrollment_year: int | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict]:
    """
    Return the list of students, optionally filtered by cohort and/or
    enrollment_year. Pagination uses (offset, limit) semantics aligned
    with SQL LIMIT/OFFSET for a smooth migration to SQLAlchemy later.
    """
    items = list(_students.values())
    if cohort is not None:
        items = [s for s in items if s["cohort"] == cohort]
    if enrollment_year is not None:
        items = [s for s in items if s["enrollment_year"] == enrollment_year]
    items = items[offset:]
    if limit is not None:
        items = items[:limit]
    return items


def create_student(
    *,
    first_name: str,
    last_name: str,
    email: str,
    cohort: Cohort,
    enrollment_year: int,
) -> dict:
    """
    Insert a new student. Email uniqueness is enforced; a collision
    raises EmailAlreadyExistsError without mutating state.
    """
    normalized_email = email.strip().lower()
    if any(s["email"] == normalized_email for s in _students.values()):
        raise EmailAlreadyExistsError(
            f"student email={normalized_email!r} already exists"
        )

    student_id = next(_student_id_gen)
    student = {
        "id": student_id,
        "first_name": first_name,
        "last_name": last_name,
        "email": normalized_email,
        "cohort": cohort,
        "enrollment_year": enrollment_year,
        "created_at": datetime.now(timezone.utc),
    }
    _students[student_id] = student
    return student


def update_student(
    student_id: int,
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    email: str | None = None,
    cohort: Cohort | None = None,
    enrollment_year: int | None = None,
) -> dict:
    """
    Partial update: only keyword arguments that are not None are
    applied. Immutable fields (id, created_at) are never touched.
    Raises StudentNotFoundError if the id is unknown and
    EmailAlreadyExistsError on conflicting email changes.
    """
    student = get_student(student_id)

    if email is not None:
        normalized_email = email.strip().lower()
        collision = any(
            s["email"] == normalized_email and s["id"] != student_id
            for s in _students.values()
        )
        if collision:
            raise EmailAlreadyExistsError(
                f"student email={normalized_email!r} already exists"
            )
        student["email"] = normalized_email

    if first_name is not None:
        student["first_name"] = first_name
    if last_name is not None:
        student["last_name"] = last_name
    if cohort is not None:
        student["cohort"] = cohort
    if enrollment_year is not None:
        student["enrollment_year"] = enrollment_year

    return student


def delete_student(student_id: int) -> int:
    """
    Remove the student and cascade-delete every grade attached to them.
    Returns the number of grades that were removed as a side effect.
    Raises StudentNotFoundError if the id is unknown.
    """
    if student_id not in _students:
        raise StudentNotFoundError(f"student id={student_id} not found")
    cascaded = _delete_grades_where(lambda g: g["student_id"] == student_id)
    del _students[student_id]
    return cascaded


# --- Subjects ---------------------------------------------------------------

def get_subject(subject_id: int) -> dict:
    """Return the subject dict. Raises SubjectNotFoundError if unknown."""
    subject = _subjects.get(subject_id)
    if subject is None:
        raise SubjectNotFoundError(f"subject id={subject_id} not found")
    return subject


def list_subjects(*, semester: int | None = None) -> list[dict]:
    """
    Return the list of subjects, optionally filtered by semester.
    """
    items = list(_subjects.values())
    if semester is not None:
        items = [s for s in items if s["semester"] == semester]
    return items


def create_subject(*, code: str, name: str, semester: int) -> dict:
    """
    Insert a new subject. Code uniqueness is enforced (case-insensitive
    normalisation is applied). Raises SubjectCodeAlreadyExistsError on
    collision.
    """
    normalized_code = code.strip().upper()
    if any(s["code"] == normalized_code for s in _subjects.values()):
        raise SubjectCodeAlreadyExistsError(
            f"subject code={normalized_code!r} already exists"
        )

    subject_id = next(_subject_id_gen)
    subject = {
        "id": subject_id,
        "code": normalized_code,
        "name": name,
        "semester": semester,
    }
    _subjects[subject_id] = subject
    return subject


def update_subject(
    subject_id: int,
    *,
    code: str | None = None,
    name: str | None = None,
    semester: int | None = None,
) -> dict:
    """
    Partial update on a subject. Immutable field (id) is never touched.
    Raises SubjectNotFoundError on unknown id, and
    SubjectCodeAlreadyExistsError on code collision.
    """
    subject = get_subject(subject_id)

    if code is not None:
        normalized_code = code.strip().upper()
        collision = any(
            s["code"] == normalized_code and s["id"] != subject_id
            for s in _subjects.values()
        )
        if collision:
            raise SubjectCodeAlreadyExistsError(
                f"subject code={normalized_code!r} already exists"
            )
        subject["code"] = normalized_code

    if name is not None:
        subject["name"] = name
    if semester is not None:
        subject["semester"] = semester

    return subject


def delete_subject(subject_id: int) -> int:
    """
    Remove the subject and cascade-delete every grade attached to it.
    Returns the number of grades removed as a side effect.
    Raises SubjectNotFoundError if the id is unknown.
    """
    if subject_id not in _subjects:
        raise SubjectNotFoundError(f"subject id={subject_id} not found")
    cascaded = _delete_grades_where(lambda g: g["subject_id"] == subject_id)
    del _subjects[subject_id]
    return cascaded


# --- Grades -----------------------------------------------------------------

def get_grade(grade_id: int) -> dict:
    """Return the grade dict. Raises GradeNotFoundError if unknown."""
    grade = _grades.get(grade_id)
    if grade is None:
        raise GradeNotFoundError(f"grade id={grade_id} not found")
    return grade


def list_grades(
    *,
    student_id: int | None = None,
    subject_id: int | None = None,
    academic_year: int | None = None,
) -> list[dict]:
    """
    Return the list of grades, optionally filtered on any combination
    of student_id, subject_id and academic_year. Used both by the
    /api/grades router and as a helper for the /api/compute/promo-*
    endpoints implemented in phase D.
    """
    items = list(_grades.values())
    if student_id is not None:
        items = [g for g in items if g["student_id"] == student_id]
    if subject_id is not None:
        items = [g for g in items if g["subject_id"] == subject_id]
    if academic_year is not None:
        items = [g for g in items if g["academic_year"] == academic_year]
    return items


def create_grade(
    *,
    student_id: int,
    subject_id: int,
    academic_year: int,
    score: float,
) -> dict:
    """
    Insert a new grade. Enforces:
      - applicative foreign keys: student_id and subject_id must exist;
      - composite uniqueness: (student_id, subject_id, academic_year)
        must not already be recorded.

    Raises StudentNotFoundError, SubjectNotFoundError, or
    DuplicateGradeError as appropriate. Mirrors the behaviour of the
    future PostgreSQL FOREIGN KEY and UNIQUE composite index.
    """
    # FK checks: delegate to the existing getters so errors stay typed.
    get_student(student_id)
    get_subject(subject_id)

    collision = any(
        g["student_id"] == student_id
        and g["subject_id"] == subject_id
        and g["academic_year"] == academic_year
        for g in _grades.values()
    )
    if collision:
        raise DuplicateGradeError(
            f"grade already exists for student_id={student_id}, "
            f"subject_id={subject_id}, academic_year={academic_year}"
        )

    grade_id = next(_grade_id_gen)
    grade = {
        "id": grade_id,
        "student_id": student_id,
        "subject_id": subject_id,
        "academic_year": academic_year,
        "score": score,
        "recorded_at": datetime.now(timezone.utc),
    }
    _grades[grade_id] = grade
    return grade


def update_grade(grade_id: int, *, score: float | None = None) -> dict:
    """
    Partial update on a grade. Only the score is editable by design:
    changing student_id, subject_id or academic_year of an already
    recorded grade has no business meaning, so the caller is expected
    to delete and recreate instead.

    Raises GradeNotFoundError if the id is unknown.
    """
    grade = get_grade(grade_id)
    if score is not None:
        grade["score"] = score
    return grade


def delete_grade(grade_id: int) -> None:
    """
    Remove a single grade. No cascade since grades are leaves of the
    data model. Raises GradeNotFoundError if the id is unknown.
    """
    if grade_id not in _grades:
        raise GradeNotFoundError(f"grade id={grade_id} not found")
    del _grades[grade_id]


# ---------------------------------------------------------------------------
# Compute helpers (promotion-scoped aggregations)
# ---------------------------------------------------------------------------
# These functions sit between the generic CRUD API above and the
# /api/compute/promo-* routers that will be added at step 1 completion.
# They encode the single selection rule shared by the three endpoints
# (promo-average, promo-statistics, promo-ranking): a promotion is
# identified by the pair (cohort, enrollment_year), and every grade
# attached to a student of that promotion is in scope.
#
# Statistical calculations (mean, median, stddev, percentiles, ranking)
# belong to the routers and are not duplicated here. The store is the
# source of truth for data access, nothing else.


def list_students_by_promotion(
    cohort: Cohort,
    enrollment_year: int,
) -> list[dict]:
    """
    Return every student enrolled in the given (cohort, enrollment_year)
    promotion. Thin wrapper over list_students, kept as its own function
    so router call sites read as domain language rather than as generic
    queries.
    """
    return list_students(cohort=cohort, enrollment_year=enrollment_year)


def list_grades_for_promotion(
    cohort: Cohort,
    enrollment_year: int,
) -> list[dict]:
    """
    Return every grade belonging to any student of the given promotion.

    The router consuming this list can compute any promotion-scoped
    statistic (arithmetic mean, median, standard deviation, quartiles,
    ranking by student average) without re-querying the store. Returns
    an empty list if no student matches the promotion.
    """
    promo_student_ids = {
        s["id"] for s in list_students_by_promotion(cohort, enrollment_year)
    }
    if not promo_student_ids:
        return []
    return [g for g in _grades.values() if g["student_id"] in promo_student_ids]


# Trigger the seed automatically when the module is first imported.
# The idempotency guard inside seed_data() makes this safe to repeat
# across uvicorn --reload cycles.
seed_data()
