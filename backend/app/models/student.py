"""
Modèle SQLAlchemy pour l'entité étudiant.

Aligné sur le contrat Pydantic StudentBase / StudentCreate / StudentRead
défini dans app/schemas/student.py. Les contraintes de longueur et les
bornes numériques sont enforcées côté base via VARCHAR(...) et
CheckConstraint, en complément de la validation Pydantic côté API.

Conventions de nommage :

* Table  : pluriel snake_case (students), aligné sur le store actuel.
* Index  : préfixe ix_<table>_<colonne(s)>.
* Check  : préfixe ck_<table>_<colonne ou règle>.
* Unique : préfixe uq_<table>_<colonne(s)>.

La cascade ON DELETE est explicite côté FK : supprimer un Student
supprime toutes ses notes (cf. store.delete_student qui cascade déjà
les grades par convention métier).
"""
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.grade import Grade


class Student(Base):
    """Étudiant inscrit au cursus universitaire."""

    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint(
            "cohort IN ('L1', 'L2', 'L3')",
            name="ck_students_cohort",
        ),
        CheckConstraint(
            "enrollment_year BETWEEN 2000 AND 2100",
            name="ck_students_enrollment_year",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    first_name: Mapped[str] = mapped_column(String(50), nullable=False)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False)

    # 254 = limite pratique RFC 5321 pour une adresse email totale
    # (64 octets pour la partie locale + @ + 189 pour le domaine).
    # EmailStr Pydantic ne fixe pas de longueur ; on borne côté SQL
    # pour éviter un VARCHAR illimité en base.
    email: Mapped[str] = mapped_column(
        String(254),
        unique=True,
        nullable=False,
    )

    # cohort est validé côté API par Literal["L1","L2","L3"], et côté DB
    # par la CheckConstraint déclarée dans __table_args__. La normalisation
    # (toujours majuscule) reste à la charge du store.
    cohort: Mapped[str] = mapped_column(String(2), nullable=False, index=True)

    enrollment_year: Mapped[int] = mapped_column(nullable=False, index=True)

    # server_default=func.now() délègue le timestamp à PostgreSQL au moment
    # de l'INSERT. Le cluster est configuré en timezone Africa/Ouagadougou
    # (vu commande 172) ; le type TIMESTAMPTZ stocke en interne en UTC et
    # reconvertit à la lecture, donc aucune perte d'information.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relation 1-N vers Grade.
    # cascade="all, delete-orphan" : si un Grade est retiré de student.grades
    #   en mémoire (côté Python), il est supprimé en base.
    # passive_deletes=True : SQLAlchemy n'émet pas de DELETE individuels avant
    #   de supprimer le Student ; il laisse PostgreSQL effectuer le cascade
    #   via la clause ON DELETE CASCADE de la FK (atomique, plus rapide).
    grades: Mapped[list["Grade"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"Student(id={self.id!r}, "
            f"first_name={self.first_name!r}, last_name={self.last_name!r}, "
            f"cohort={self.cohort!r}, enrollment_year={self.enrollment_year!r})"
        )