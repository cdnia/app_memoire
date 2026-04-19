"""
Configuration SQLAlchemy : moteur, session factory, Base déclarative.

Ce module centralise l'accès à la base de données PostgreSQL pour
l'ensemble de l'API. Il expose :

* ``engine``        : le moteur SQLAlchemy (pool de connexions TCP)
* ``SessionLocal``  : factory de sessions (une session par requête HTTP)
* ``Base``          : classe mère déclarative pour tous les modèles
* ``get_db``        : dépendance FastAPI qui fournit une session par requête
* ``check_database_connection``  : helper pour les health checks K8s

Le dimensionnement du pool (pool_size, max_overflow, pool_pre_ping)
est paramétrable via Settings et correspond au chapitre 3 §étape 3
du mémoire, qui mentionne :

    « La configuration du pool de connexions SQLAlchemy est dimensionnée
    pour supporter les pics de charge des scénarios L2 et L3 sans
    épuiser les connexions PostgreSQL. Le paramètre pool_pre_ping=True
    assure la robustesse en vérifiant la vivacité de chaque connexion
    avant utilisation. »
"""
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# ----------------------------------------------------------------------
# Moteur SQLAlchemy
# ----------------------------------------------------------------------
# Le moteur est construit **une seule fois** au chargement du module.
# SQLAlchemy n'ouvre aucune connexion tant que la première query n'a pas
# été exécutée : c'est un comportement documenté (« lazy connection »).
#
# On lit la configuration via get_settings() qui est elle-même mise en
# cache par @lru_cache ; les lectures de .env / variables d'environnement
# ne se font donc qu'une seule fois.
# ----------------------------------------------------------------------
_settings = get_settings()

engine = create_engine(
    _settings.database_url,
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
    pool_pre_ping=_settings.db_pool_pre_ping,
    echo=_settings.debug,
)

# ----------------------------------------------------------------------
# SessionLocal : factory de sessions
# ----------------------------------------------------------------------
# `expire_on_commit=False` évite que les attributs d'un objet ORM soient
# invalidés après un commit. Utile avec FastAPI où on renvoie souvent
# l'objet au client immédiatement après l'avoir commité.
# ----------------------------------------------------------------------
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


# ----------------------------------------------------------------------
# Base déclarative
# ----------------------------------------------------------------------
# Tous les modèles SQLAlchemy (à créer dans app/models/) hériteront de
# cette classe. C'est la syntaxe recommandée par SQLAlchemy 2.0
# (remplace l'ancienne fonction declarative_base() de la série 1.x).
# ----------------------------------------------------------------------
class Base(DeclarativeBase):
    """Classe mère de tous les modèles ORM de l'application."""

    pass


# ----------------------------------------------------------------------
# Dépendance FastAPI : get_db
# ----------------------------------------------------------------------
# À utiliser dans les signatures de route comme suit :
#
#     from fastapi import Depends
#     from sqlalchemy.orm import Session
#     from app.database import get_db
#
#     @router.get("/students/{id}")
#     def read_student(id: int, db: Session = Depends(get_db)):
#         return db.get(Student, id)
#
# Pattern officiel FastAPI : un générateur qui ``yield`` la session,
# puis la ferme en ``finally`` — ce qui garantit la libération même
# si la route lève une exception. La session est ainsi restituée au
# pool à chaque fin de requête HTTP.
# ----------------------------------------------------------------------
def get_db() -> Generator[Session, None, None]:
    """Fournit une session SQLAlchemy scopée sur une requête HTTP."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----------------------------------------------------------------------
# Helper pour les health checks
# ----------------------------------------------------------------------
# Utilisé par l'endpoint /readyz (K8s readiness probe) pour vérifier
# que la base de données est joignable avant d'accepter du trafic.
# ----------------------------------------------------------------------
def check_database_connection() -> bool:
    """
    Teste la connectivité à PostgreSQL en exécutant ``SELECT 1``.

    Retourne ``True`` si la base répond, ``False`` si elle est injoignable
    ou refuse la connexion. Cette fonction ne lève jamais d'exception ;
    elle est sûre à appeler depuis un endpoint de readiness.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False