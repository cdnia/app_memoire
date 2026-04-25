"""
Modèle SQLAlchemy pour l'entité matière (subject).

Aligné sur le contrat Pydantic SubjectBase / SubjectCreate / SubjectRead
défini dans app/schemas/subject.py. Une matière représente un cours
évalué, identifié par un code métier court et unique (ex. "INFO-S3-01")
et rattaché à l'un des six semestres du cursus Licence.

La table ne porte pas de timestamp : les matières sont des données de
référence relativement stables, le suivi historique de leur création
n'apporte pas de valeur métier. Le contrat Pydantic SubjectRead n'expose
d'ailleurs aucun timestamp.
"""
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.grade import Grade


class Subject(Base):
    """Matière (cours évalué) du cursus."""

    __tablename__ = "subjects"
    __table_args__ = (
        CheckConstraint(
            "semester BETWEEN 1 AND 6",
            name="ck_subjects_semester",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # Code métier court (ex. "INFO-S3-01"). Toujours stocké en majuscule
    # (normalisation par le store via .strip().upper()).
    code: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)

    semester: Mapped[int] = mapped_column(nullable=False, index=True)

    # Relation 1-N vers Grade. Mêmes options de cascade que Student.grades.
    grades: Mapped[list["Grade"]] = relationship(
        back_populates="subject",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"Subject(id={self.id!r}, code={self.code!r}, "
            f"semester={self.semester!r})"
        )