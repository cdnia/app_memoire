"""
Schémas Pydantic pour l'entité note (grade).

Une note est la jointure triple entre un étudiant, une matière et une
année universitaire. C'est la table centrale du modèle, celle qui
accumulera les 100 000 enregistrements mentionnés au chapitre 3
§étape 1 du mémoire.

Convention adoptée :

* GradeBase    : champs communs, parent non instancié directement.
* GradeCreate  : payload attendu pour POST /api/grades.
* GradeUpdate  : payload attendu pour PUT /api/grades/{id}.
                 Seul le score est modifiable en pratique (on ne
                 change pas l'étudiant ou la matière d'une note
                 déjà saisie ; on la supprime et on en crée une
                 nouvelle).
* GradeRead    : payload renvoyé par l'API, incluant id et
                 recorded_at générés côté serveur.

Le score est typé float avec une contrainte [0, 20] appliquée par
Pydantic. Côté base de données, le type physique restera numeric(4,2)
pour une précision exacte, mais le contrat JSON reste un nombre
standard — simple à consommer par un client frontend.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GradeBase(BaseModel):
    """Champs communs à tous les schémas note."""

    student_id: int = Field(
        ...,
        ge=1,
        description="Identifiant de l'étudiant concerné (FK vers students.id).",
        examples=[42],
    )
    subject_id: int = Field(
        ...,
        ge=1,
        description="Identifiant de la matière évaluée (FK vers subjects.id).",
        examples=[7],
    )
    academic_year: int = Field(
        ...,
        ge=2000,
        le=2100,
        description="Année universitaire de la note (année de début, ex. 2024 pour 2024-2025).",
        examples=[2024],
    )
    score: float = Field(
        ...,
        ge=0.0,
        le=20.0,
        description="Note sur 20, avec 2 décimales de précision.",
        examples=[14.5],
    )


class GradeCreate(GradeBase):
    """Payload attendu pour POST /api/grades."""

    pass


class GradeUpdate(BaseModel):
    """
    Payload attendu pour PUT /api/grades/{id}.

    Seul le score est modifiable. Changer l'étudiant, la matière
    ou l'année universitaire d'une note existante n'a pas de sens
    métier : on supprime la note et on en crée une nouvelle.
    """

    score: float | None = Field(default=None, ge=0.0, le=20.0)


class GradeRead(GradeBase):
    """Payload renvoyé par l'API pour toute lecture ou écriture réussie."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        ...,
        description="Identifiant unique de la note, généré par le serveur.",
        examples=[12345],
    )
    recorded_at: datetime = Field(
        ...,
        description="Horodatage UTC de saisie de la note.",
    )