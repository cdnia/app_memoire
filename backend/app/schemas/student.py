"""
Schémas Pydantic pour l'entité étudiant.

Ces schémas définissent le contrat public de l'API pour l'entité
student. Ils sont indépendants de la couche de persistance : quand on
migrera la base de données vers PostgreSQL (étape 3 du chapitre 3),
les modèles SQLAlchemy vivront dans app/models/, mais ces schémas
resteront strictement identiques. La conversion ORM -> schéma se fera
via StudentRead.model_validate(orm_object), grâce à l'option
from_attributes=True activée sur StudentRead.

Convention adoptée (pattern communautaire FastAPI) :

* StudentBase    : champs communs, parent non instancié directement.
* StudentCreate  : payload attendu pour POST /api/students.
* StudentUpdate  : payload attendu pour PUT /api/students/{id}.
                   Tous les champs y sont optionnels (mise à jour
                   partielle).
* StudentRead    : payload renvoyé par l'API pour toute lecture ou
                   après une écriture réussie. Inclut id et
                   created_at, générés côté serveur.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# Type partagé : les trois cohortes acceptées pour un étudiant
# (L1, L2, L3). Literal garantit que Pydantic rejette toute autre
# valeur avec une réponse HTTP 422 Unprocessable Entity.
Cohort = Literal["L1", "L2", "L3"]


class StudentBase(BaseModel):
    """Champs communs à tous les schémas étudiant."""

    first_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Prénom de l'étudiant.",
        examples=["Awa"],
    )
    last_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Nom de famille de l'étudiant.",
        examples=["Ouedraogo"],
    )
    email: EmailStr = Field(
        ...,
        description="Adresse email, validée au format RFC 5322.",
        examples=["awa.ouedraogo@ujkz.bf"],
    )
    cohort: Cohort = Field(
        ...,
        description="Cohorte de l'étudiant (L1, L2 ou L3).",
        examples=["L2"],
    )
    enrollment_year: int = Field(
        ...,
        ge=2000,
        le=2100,
        description="Année universitaire d'inscription initiale.",
        examples=[2024],
    )


class StudentCreate(StudentBase):
    """Payload attendu pour POST /api/students."""

    pass


class StudentUpdate(BaseModel):
    """
    Payload attendu pour PUT /api/students/{id}.

    Tous les champs sont optionnels : le client n'envoie que ceux
    qu'il veut modifier. L'implémentation du router ignorera les
    champs absents (valeur None) et mettra à jour uniquement les
    autres.
    """

    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = None
    cohort: Cohort | None = None
    enrollment_year: int | None = Field(default=None, ge=2000, le=2100)


class StudentRead(StudentBase):
    """Payload renvoyé par l'API pour toute lecture ou écriture réussie."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        ...,
        description="Identifiant unique, généré par le serveur.",
        examples=[42],
    )
    created_at: datetime = Field(
        ...,
        description="Horodatage UTC de création de l'enregistrement.",
    )