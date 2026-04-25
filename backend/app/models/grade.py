"""
Modèle SQLAlchemy pour l'entité note (grade).

Aligné sur le contrat Pydantic GradeBase / GradeCreate / GradeUpdate /
GradeRead défini dans app/schemas/grade.py. Une note matérialise la
jointure triple (student, subject, academic_year) avec un score sur 20.

Cette table est la table centrale du modèle expérimental :
* C'est elle qui accueille les volumes les plus importants (cible
  100 000 lignes pour 5 000 étudiants — chapitre 3 §étape 1).
* C'est elle qui est lue intensivement par les endpoints
  /api/compute/promo-* (statistiques, classement) durant les tests
  de charge k6 du chapitre 3.

Précision du score :
* Côté SQL  : Numeric(4, 2) → 4 chiffres dont 2 décimales, précision
              exacte (pas d'erreur d'arrondi binaire). Borné à [0, 20]
              par CheckConstraint.
* Côté ORM  : asdecimal=False force le retour en float Python plutôt
              qu'en Decimal, aligné sur le contrat Pydantic.

Contrainte d'unicité composite :
* (student_id, subject_id, academic_year) doit être unique. Un étudiant
  ne peut pas avoir deux notes pour la même matière dans la même année
  universitaire. Reflète le store (cf. DuplicateGradeError).
"""
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Subject


class Grade(Base):
    """Note obtenue par un étudiant pour une matière, dans une année donnée."""

    __tablename__ = "grades"
    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "subject_id",
            "academic_year",
            name="uq_grades_student_subject_year",
        ),
        CheckConstraint(
            "academic_year BETWEEN 2000 AND 2100",
            name="ck_grades_academic_year",
        ),
        CheckConstraint(
            "score >= 0 AND score <= 20",
            name="ck_grades_score_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # FK vers students.id avec ON DELETE CASCADE : si on supprime un
    # étudiant, toutes ses notes sont supprimées par PostgreSQL en
    # une seule opération atomique.
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Idem pour subjects.id.
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Année universitaire (année de début, ex: 2024 pour 2024-2025).
    # L'index séparé sur cette colonne sert les requêtes des endpoints
    # /api/compute/promo-* qui filtrent par année (la contrainte UNIQUE
    # composite ne suffirait pas car son ordre de colonnes commence par
    # student_id, donc elle ne sert pas un WHERE academic_year = ?).
    academic_year: Mapped[int] = mapped_column(nullable=False, index=True)

    # Score sur 20, précision 0.01 stockée mais usage à 0.5 par convention
    # de saisie (voir store.seed_data : round(score * 2) / 2).
    score: Mapped[float] = mapped_column(
        Numeric(precision=4, scale=2, asdecimal=False),
        nullable=False,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relations N-1 vers les deux parents.
    student: Mapped["Student"] = relationship(back_populates="grades")
    subject: Mapped["Subject"] = relationship(back_populates="grades")

    def __repr__(self) -> str:
        return (
            f"Grade(id={self.id!r}, "
            f"student_id={self.student_id!r}, subject_id={self.subject_id!r}, "
            f"academic_year={self.academic_year!r}, score={self.score!r})"
        )