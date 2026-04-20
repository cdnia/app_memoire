"""
Schémas Pydantic pour l'entité matière (subject).

Ces schémas décrivent le contrat public de l'API pour la consultation
et la manipulation des matières. Une matière représente un cours ou
une unité d'enseignement évaluée, affectée à un semestre du cursus.

Convention adoptée (identique aux autres schémas du projet) :

* SubjectBase    : champs communs, parent non instancié directement.
* SubjectCreate  : payload attendu pour POST /api/subjects.
* SubjectUpdate  : payload attendu pour PUT /api/subjects/{id}.
                   Tous les champs y sont optionnels.
* SubjectRead    : payload renvoyé par l'API pour toute lecture ou
                   après une écriture réussie. Inclut l'id généré
                   côté serveur.

Les contraintes du mémoire (chapitre 3 §étape 1) exigent environ
50 matières réparties sur 6 semestres, ce qui justifie la contrainte
ge=1, le=6 sur le champ semester.
"""
from pydantic import BaseModel, ConfigDict, Field


class SubjectBase(BaseModel):
    """Champs communs à tous les schémas matière."""

    code: str = Field(
        ...,
        min_length=2,
        max_length=20,
        description="Code métier court et unique de la matière.",
        examples=["INFO101"],
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Intitulé complet de la matière.",
        examples=["Algorithmique et structures de données"],
    )
    semester: int = Field(
        ...,
        ge=1,
        le=6,
        description="Semestre du cursus Licence auquel la matière est rattachée (1 à 6).",
        examples=[3],
    )


class SubjectCreate(SubjectBase):
    """Payload attendu pour POST /api/subjects."""

    pass


class SubjectUpdate(BaseModel):
    """
    Payload attendu pour PUT /api/subjects/{id}.

    Tous les champs sont optionnels. Le client n'envoie que ceux
    qu'il souhaite modifier ; les autres conservent leur valeur
    actuelle côté serveur.
    """

    code: str | None = Field(default=None, min_length=2, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    semester: int | None = Field(default=None, ge=1, le=6)


class SubjectRead(SubjectBase):
    """Payload renvoyé par l'API pour toute lecture ou écriture réussie."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        ...,
        description="Identifiant unique, généré par le serveur.",
        examples=[7],
    )