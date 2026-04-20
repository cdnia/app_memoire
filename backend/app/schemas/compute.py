"""
Schémas Pydantic pour l'endpoint /api/compute.

Contrairement aux autres schémas du projet (student, subject, grade)
qui modélisent des entités persistantes, ce module modélise des
payloads de requête et de réponse pour des opérations de calcul.

L'endpoint /api/compute propose trois opérations, chacune avec un
profil CPU différent, pour permettre d'observer le comportement des
stratégies d'autoscaling face à des charges CPU-intensives variées
(cf. chapitre 2 §module 1 et chapitre 3 §3.1.1 du mémoire) :

* promo_average    : moyenne des notes d'une promotion donnée.
                     Charge CPU légère à modérée.
* promo_statistics : moyenne, médiane, écart-type, min, max et
                     percentiles (P25, P75, P90) pour la promotion.
                     Charge CPU modérée.
* promo_ranking    : classement complet de la promotion par moyenne
                     décroissante.
                     Charge CPU élevée (tri sur potentiellement
                     plusieurs centaines d'étudiants).

Chaque opération accepte un paramètre optionnel cpu_load_factor qui
multiplie artificiellement la charge CPU via une boucle de calcul
fictive. Ce paramètre est destiné aux scripts k6 qui souhaitent
forcer une charge CPU reproductible indépendamment du volume de
données.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Type partagé : une promotion est identifiée par une cohorte
# et une année d'entrée. On réutilise les mêmes valeurs que
# pour StudentBase.cohort.
Cohort = Literal["L1", "L2", "L3"]


class PromoQuery(BaseModel):
    """
    Paramètres communs aux trois opérations de calcul.

    Identifie la promotion ciblée (cohort + enrollment_year) et
    permet éventuellement d'amplifier la charge CPU via
    cpu_load_factor.

    L'option extra="forbid" rejette toute clé supplémentaire
    inattendue dans la requête (par ex. une faute de frappe comme
    "cohrt" au lieu de "cohort" produira un 422 explicite plutôt
    qu'être silencieusement ignorée).
    """

    model_config = ConfigDict(extra="forbid")

    cohort: Cohort = Field(
        ...,
        description="Cohorte ciblée (L1, L2 ou L3).",
        examples=["L2"],
    )
    enrollment_year: int = Field(
        ...,
        ge=2000,
        le=2100,
        description="Année universitaire d'entrée de la promotion.",
        examples=[2024],
    )
    cpu_load_factor: int = Field(
        default=1,
        ge=1,
        le=1000,
        description=(
            "Multiplicateur de charge CPU artificielle. "
            "1 = charge nominale, 10 = 10x plus de travail CPU. "
            "Utilisé par les scripts k6 pour les tests de charge."
        ),
        examples=[1],
    )


class PromoAverageResponse(BaseModel):
    """Réponse de POST /api/compute/promo-average."""

    cohort: Cohort
    enrollment_year: int
    student_count: int = Field(
        ...,
        ge=0,
        description="Nombre d'étudiants de la promotion pris en compte.",
    )
    average: float = Field(
        ...,
        ge=0.0,
        le=20.0,
        description="Moyenne arithmétique des notes de la promotion.",
    )


class PromoStatisticsResponse(BaseModel):
    """Réponse de POST /api/compute/promo-statistics."""

    cohort: Cohort
    enrollment_year: int
    student_count: int = Field(..., ge=0)
    grade_count: int = Field(
        ...,
        ge=0,
        description="Nombre total de notes agrégées (tous étudiants confondus).",
    )
    average: float = Field(..., ge=0.0, le=20.0)
    median: float = Field(..., ge=0.0, le=20.0)
    stddev: float = Field(
        ...,
        ge=0.0,
        description="Écart-type des notes.",
    )
    min: float = Field(..., ge=0.0, le=20.0)
    max: float = Field(..., ge=0.0, le=20.0)
    p25: float = Field(..., ge=0.0, le=20.0, description="25e percentile.")
    p75: float = Field(..., ge=0.0, le=20.0, description="75e percentile.")
    p90: float = Field(..., ge=0.0, le=20.0, description="90e percentile.")


class RankingEntry(BaseModel):
    """Un étudiant du classement avec sa moyenne."""

    rank: int = Field(..., ge=1, description="Rang dans la promotion (1 = meilleure moyenne).")
    student_id: int
    first_name: str
    last_name: str
    average: float = Field(..., ge=0.0, le=20.0)


class PromoRankingResponse(BaseModel):
    """Réponse de POST /api/compute/promo-ranking."""

    cohort: Cohort
    enrollment_year: int
    student_count: int = Field(..., ge=0)
    ranking: list[RankingEntry] = Field(
        ...,
        description="Classement complet de la promotion, du meilleur au moins bon.",
    )