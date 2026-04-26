"""
Seed script for the academic database.

Populates students, subjects and grades with a deterministic dataset
suitable for chapter 3 reproducibility (smoke tests, k6 load tests,
classroom demos). The data shape matches what the in-memory store
used to generate at chapter 3 step 1 of the thesis: 48 subjects
covering the full LICENCE catalog, 50 students split 17/17/16
across L1/L2/L3, and 10 grades per student, for a total of 500
grades. The same seed (random.Random(42)) is reused so empirical
fingerprints recorded earlier (e.g. student id=1 = Mariam Konate,
L1/2024 average = 11.98) remain reproducible after the migration
from in-memory dicts to PostgreSQL.

Usage from backend/:

    python -m scripts.seed_db
        Idempotent seed. Skips silently if the database already
        contains at least one student.

    python -m scripts.seed_db --reset
        Truncate students, subjects and grades (cascading via
        TRUNCATE ... RESTART IDENTITY CASCADE), then re-seed.
        Useful before running tests that rely on exact id values.

The script bypasses store.create_X(...) deliberately. Those
functions issue a per-call db.commit(), which would break the
single-transaction property we want here: 600 INSERTs are batched
into one transaction so that an error mid-way leaves the database
exactly as it was. Inserting Student/Subject/Grade ORM objects
directly is also faster (no round-trip per row) and is acceptable
because the seed data has already been normalised in the source
constants below.

Progress messages are written to stderr so that stdout stays
available for any future structured output (JSON summary,
fingerprint dump). This follows the Unix convention where info
messages don't pollute the data stream.
"""
from __future__ import annotations

import argparse
import random
import sys
import unicodedata
from typing import Literal

from sqlalchemy import func, select, text

from app.database import SessionLocal
from app.models import Grade, Student, Subject

# ---------------------------------------------------------------------------
# Constants reproduced from the original in-memory store
# ---------------------------------------------------------------------------
# These are the deterministic inputs of the seed. Changing any of them
# (adding a name, reordering subjects, bumping SEED) breaks every recorded
# fingerprint downstream and invalidates the corresponding entries in any
# k6 baseline. They are intentionally kept verbatim from the original
# implementation that lived in app/store.py before sub-step 3f.

SEED: int = 42

Cohort = Literal["L1", "L2", "L3"]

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

# Burkinabè given names, cross-checked against public onomastics
# sources (NamSor, WorldNames, Forebears). The split by gender is
# informational only; the seed uses both lists uniformly via the
# 50/50 _rng.random() draw below.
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
# Helpers reproduced from the original seed (private by convention)
# ---------------------------------------------------------------------------

def _strip_accents(value: str) -> str:
    """Return an ASCII-safe lowercase version of a name (for emails)."""
    decomposed = unicodedata.normalize("NFD", value)
    ascii_bytes = decomposed.encode("ascii", "ignore")
    return ascii_bytes.decode("ascii").lower()


def _build_email(first_name: str, last_name: str, student_id: int) -> str:
    """Build a unique-by-construction email."""
    local = f"{_strip_accents(first_name)}.{_strip_accents(last_name)}{student_id}"
    return f"{local}@etu.u-jkz.bf"


def _assign_cohort_for_index(index: int) -> tuple[Cohort, int]:
    """Map a seeding index in [0, 49] to (cohort, enrollment_year)."""
    if index < 17:
        return "L1", 2024
    if index < 34:
        return "L2", 2023
    return "L3", 2022


def _academic_year_for(enrollment_year: int, semester: int) -> int:
    """Map (enrollment_year, semester) to the calendar academic year."""
    return enrollment_year + (semester - 1) // 2


# ---------------------------------------------------------------------------
# Logging on stderr
# ---------------------------------------------------------------------------

def log(msg: str) -> None:
    """Emit a progress message on stderr, flushed immediately."""
    print(msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Reset and seed entry points
# ---------------------------------------------------------------------------

def reset_database() -> None:
    """
    Truncate students, subjects and grades, restarting the identity
    sequences so that the next inserts start at id=1. Uses a single
    TRUNCATE statement with RESTART IDENTITY CASCADE so the operation
    is atomic and resets the SERIAL counters at the same time.

    Note: TRUNCATE bypasses ON DELETE triggers and is much faster than
    DELETE FROM. The CASCADE keyword propagates the truncation to
    grades automatically because of the FK on grades.student_id and
    grades.subject_id.
    """
    log("--reset: truncating students, subjects, grades")
    with SessionLocal() as db:
        db.execute(
            text(
                "TRUNCATE TABLE students, subjects, grades "
                "RESTART IDENTITY CASCADE"
            )
        )
        db.commit()


def seed_database() -> None:
    """
    Populate the three tables in a single transaction.

    Order of operations:
      1. Insert the 48 subjects in declaration order. Their ids will
         be 1..48.
      2. Insert the 50 students. Their ids will be 1..50. The PRNG is
         consumed three times per student (gender pick, first_name,
         last_name).
      3. Insert the 500 grades. The PRNG is consumed once per student
         for the subject sample, then once per grade for the score
         draw.

    The function is idempotent at the row level: it only runs if all
    three tables are empty. If at least one student exists, it logs
    a skip message and returns without touching the database.
    """
    rng = random.Random(SEED)

    with SessionLocal() as db:
        existing = db.scalar(select(func.count()).select_from(Student))
        if existing:
            log(f"Database already contains {existing} students; skipping seed.")
            log("Use --reset to wipe and re-seed.")
            return

        # --- Subjects ---
        subjects: list[Subject] = []
        for code, name, semester in SUBJECT_CATALOG:
            subject = Subject(code=code, name=name, semester=semester)
            db.add(subject)
            subjects.append(subject)
        # Flush so subjects get their auto-generated ids before grades
        # reference them. No commit yet — the whole seed is one
        # transaction.
        db.flush()
        log(f"Inserted {len(subjects)} subjects.")

# --- Students ---
        # Inserted one at a time so that each student.id is known
        # before its email is computed. We can't insert 50 rows in
        # a single batch and patch the emails afterwards because
        # the email column is both UNIQUE and NOT NULL, so any
        # placeholder strategy needs values that are valid at the
        # row level *and* distinct across the batch. Single-row
        # inserts side-step the entire problem.
        students: list[Student] = []
        for index in range(50):
            cohort, enrollment_year = _assign_cohort_for_index(index)
            pool = MALE_GIVEN_NAMES if rng.random() < 0.5 else FEMALE_GIVEN_NAMES
            first_name = rng.choice(pool)
            last_name = rng.choice(FAMILY_NAMES)

            # Insert a row with a temporary, deterministic email so
            # the row is valid at insert time. After flush(), the
            # id is known and we update the email to its real value
            # in the same transaction (no commit between the two).
            student = Student(
                first_name=first_name,
                last_name=last_name,
                email=f"placeholder_{index}@invalid",
                cohort=cohort,
                enrollment_year=enrollment_year,
            )
            db.add(student)
            db.flush()  # student.id is now populated
            student.email = _build_email(
                first_name, last_name, student.id
            )
            db.flush()  # persist the real email
            students.append(student)
        log(f"Inserted {len(students)} students.")
                
        # --- Grades ---
        # Index subjects by id for fast cohort-scoped sampling.
        subjects_by_id = {s.id: s for s in subjects}
        grades_inserted = 0

        for student in students:
            max_semester = {"L1": 2, "L2": 4, "L3": 6}[student.cohort]
            accessible = [s for s in subjects if s.semester <= max_semester]
            grade_count = min(10, len(accessible))
            selected = rng.sample(accessible, grade_count)

            for subject in selected:
                academic_year = _academic_year_for(
                    student.enrollment_year, subject.semester
                )
                raw = rng.gauss(mu=12.0, sigma=3.5)
                score = round(max(0.0, min(20.0, raw)) * 2) / 2

                db.add(
                    Grade(
                        student_id=student.id,
                        subject_id=subject.id,
                        academic_year=academic_year,
                        score=score,
                    )
                )
                grades_inserted += 1

        db.commit()
        log(f"Inserted {grades_inserted} grades.")
        log(f"Done. Total: {len(subjects)} subjects, {len(students)} students, {grades_inserted} grades.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed the academic database with deterministic test data.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Truncate students, subjects and grades before seeding. "
            "Restarts the identity sequences so that the new ids start at 1."
        ),
    )
    args = parser.parse_args()

    if args.reset:
        reset_database()
    seed_database()


if __name__ == "__main__":
    main()