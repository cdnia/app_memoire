"""
Configuration de l'application.

Toutes les valeurs sont chargées depuis les variables d'environnement
(ou un fichier .env en développement local), puis validées par Pydantic.

Priorité de résolution (la plus haute gagne) :
    1. Arguments passés à Settings() au moment de l'instanciation
    2. Variables d'environnement du processus
    3. Fichier .env (dev local uniquement)
    4. Valeurs par défaut définies ci-dessous

Dans le contexte Kubernetes, les variables d'environnement sont injectées
par les ConfigMap (paramètres non sensibles) et les Secret (mot de passe
PostgreSQL). Ce mécanisme est conforme au chapitre 3 §étape 6 du mémoire.
"""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration centralisée de l'application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --------------------------------------------------------------
    # Application
    # --------------------------------------------------------------
    app_name: str = Field(
        default="Academic API",
        description="Titre de l'API exposé dans /docs (Swagger UI).",
    )
    app_version: str = Field(
        default="0.1.0",
        description="Version sémantique de l'API.",
    )
    debug: bool = Field(
        default=False,
        description="Active les logs verbeux et le rechargement à chaud.",
    )

    # --------------------------------------------------------------
    # PostgreSQL
    # --------------------------------------------------------------
    postgres_host: str = Field(
        default="127.0.0.1",
        description="Hôte PostgreSQL. En K8s, nom du service (ex: 'postgres').",
    )
    postgres_port: int = Field(
        default=5432,
        description="Port PostgreSQL.",
    )
    postgres_user: str = Field(
        default="appuser",
        description="Utilisateur PostgreSQL.",
    )
    postgres_password: str = Field(
        default="change_me",
        description="Mot de passe PostgreSQL. En K8s, vient d'un Secret.",
    )
    postgres_db: str = Field(
        default="app_memoire",
        description="Nom de la base de données.",
    )

    # --------------------------------------------------------------
    # Pool de connexions SQLAlchemy
    # --------------------------------------------------------------
    db_pool_size: int = Field(
        default=10,
        description="Nombre de connexions persistantes dans le pool.",
    )
    db_max_overflow: int = Field(
        default=20,
        description="Connexions supplémentaires autorisées en cas de pic.",
    )
    db_pool_pre_ping: bool = Field(
        default=True,
        description="Vérifie la vivacité d'une connexion avant de la réutiliser.",
    )

    # --------------------------------------------------------------
    # Observabilité
    # --------------------------------------------------------------
    metrics_enabled: bool = Field(
        default=True,
        description="Active l'endpoint /metrics pour Prometheus.",
    )

    # --------------------------------------------------------------
    # Propriété calculée : URL de connexion PostgreSQL
    # --------------------------------------------------------------
    @property
    def database_url(self) -> str:
        """
        Construit l'URL de connexion SQLAlchemy au format attendu par psycopg v3.

        Le préfixe 'postgresql+psycopg' dirige explicitement SQLAlchemy vers
        le driver psycopg 3 (et non l'ancien psycopg2).
        """
        return (
            f"postgresql+psycopg://"
            f"{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}"
            f"/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Renvoie un singleton Settings.

    Le décorateur @lru_cache garantit qu'une seule instance est créée pour
    toute la durée de vie du processus, évitant de relire le fichier .env
    ou les variables d'environnement à chaque appel.

    Pour les tests, on pourra faire : get_settings.cache_clear()
    avant d'instancier avec des valeurs custom.
    """
    return Settings()