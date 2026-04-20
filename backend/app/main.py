"""
Point d'entrée de l'application FastAPI.

Ce module instancie l'application, configure l'instrumentation Prometheus
(conditionnelle) et l'accès inter-origines (CORS) pour le front-end Vite
local, et expose les endpoints transverses : accueil, liveness probe et
readiness probe. Les quatre routers métier (students, subjects, grades,
compute) sont inclus et leurs exceptions du store sont traduites en codes
HTTP (404 ou 409) par les handlers globaux.

Ce fichier couvre les étapes 1 et 2 du chapitre 3 du mémoire :
« Développement du back-end (FastAPI) » puis « Développement du front-end
(React) » pour la partie réglage CORS nécessaire aux appels fetch
cross-origin.
"""
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import check_database_connection
from app.routers import compute, grades, students, subjects
from app.store import (
    DuplicateGradeError,
    EmailAlreadyExistsError,
    GradeNotFoundError,
    StoreError,
    StudentNotFoundError,
    SubjectCodeAlreadyExistsError,
    SubjectNotFoundError,
)


# ----------------------------------------------------------------------
# Chargement de la configuration (singleton via lru_cache)
# ----------------------------------------------------------------------
settings = get_settings()


# ----------------------------------------------------------------------
# Instanciation de l'application FastAPI
# ----------------------------------------------------------------------
# - title, version, description : utilisés par FastAPI pour générer
#   automatiquement la documentation interactive OpenAPI (Swagger UI à
#   l'adresse /docs et ReDoc à /redoc).
# - debug : active les logs verbeux et les tracebacks complets dans
#   les réponses d'erreur. Doit rester False en production.
# ----------------------------------------------------------------------
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "API académique expérimentale pour l'étude comparative "
        "des stratégies d'autoscaling Kubernetes "
        "(HPA, VPA, Cluster Autoscaler, KEDA)."
    ),
    debug=settings.debug,
)


# ----------------------------------------------------------------------
# Instrumentation Prometheus
# ----------------------------------------------------------------------
# L'instrumentator ajoute un middleware qui enregistre automatiquement
# des métriques par requête : http_requests_total, http_request_duration
# _seconds, etc. L'appel à .expose(app) ajoute l'endpoint /metrics que
# Prometheus scrapera périodiquement.
#
# Les endpoints /metrics, /livez et /readyz sont **exclus** de
# l'instrumentation : ce sont des endpoints de contrôle (Prometheus
# scrape, probes K8s) qui sont appelés à haute fréquence et de façon
# automatique. Les inclure dans http_requests_total gonflerait
# artificiellement les compteurs et masquerait le trafic métier réel
# (/students, /grades, /compute) généré par k6 durant les scénarios
# de charge du chapitre 3.
#
# Si metrics_enabled est False (par exemple pour un test de référence
# où on veut mesurer le surcoût d'instrumentation), on n'instrumente pas.
# ----------------------------------------------------------------------
if settings.metrics_enabled:
    Instrumentator(
        excluded_handlers=["/metrics", "/livez", "/readyz"],
    ).instrument(app).expose(app, include_in_schema=False)


# ----------------------------------------------------------------------
# CORS (Cross-Origin Resource Sharing)
# ----------------------------------------------------------------------
# Le front-end React est servi sur http://localhost:3000 durant le
# développement local, tandis que l'API FastAPI écoute sur le port
# 8000. Sans CORS, les navigateurs bloquent les requêtes fetch qui
# traversent cette frontière d'origine.
#
# CORSMiddleware est enregistré *après* l'instrumentator Prometheus
# dans le code, ce qui le place plus à l'extérieur du stack ASGI.
# C'est volontaire : les middlewares ASGI sont exécutés en ordre
# inverse d'enregistrement sur les requêtes entrantes (dernier
# ajouté = premier exécuté). En plaçant CORS au plus extérieur, on
# s'assure que toute réponse — succès ou erreur propagée depuis un
# middleware intérieur — reçoit bien les headers Access-Control-*
# que le navigateur attend.
#
# allow_credentials=True est compatible avec l'énumération explicite
# des origines (jamais avec "*"). Les deux variantes localhost /
# 127.0.0.1 sont listées séparément parce qu'elles sont considérées
# comme des origines distinctes par le navigateur, et Vite peut
# servir sous l'une ou l'autre selon la résolution DNS locale.
# ----------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------------------------
# Handlers globaux d'exceptions métier du store
# ----------------------------------------------------------------------
# Les routers (students, subjects, grades, compute) délèguent sans
# try/except au module app.store, qui lève des exceptions typées
# quand une règle métier échoue. Les handlers ci-dessous interceptent
# ces exceptions au niveau de l'application et les convertissent en
# réponses HTTP conformes aux conventions REST :
#
#   - Les trois exceptions de type « ressource introuvable » (Student,
#     Subject, Grade) deviennent HTTP 404 Not Found.
#   - Les trois exceptions de contrainte d'unicité (Email, SubjectCode,
#     composite Grade) deviennent HTTP 409 Conflict.
#   - Un handler de secours sur StoreError renvoie 500 si une nouvelle
#     sous-classe venait à être ajoutée au store sans handler dédié.
#
# Enregistrer des handlers distincts par sous-classe (plutôt qu'un seul
# handler sur StoreError avec un dispatch isinstance) rend le mapping
# plus lisible et plus directement maintenable : FastAPI choisit le
# handler le plus spécifique disponible.
# ----------------------------------------------------------------------

def _not_found_response(exc: Exception) -> JSONResponse:
    """Fabrique de réponse commune pour les 404 métier."""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


def _conflict_response(exc: Exception) -> JSONResponse:
    """Fabrique de réponse commune pour les 409 métier."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": str(exc)},
    )


@app.exception_handler(StudentNotFoundError)
def handle_student_not_found(request: Request, exc: StudentNotFoundError):
    return _not_found_response(exc)


@app.exception_handler(SubjectNotFoundError)
def handle_subject_not_found(request: Request, exc: SubjectNotFoundError):
    return _not_found_response(exc)


@app.exception_handler(GradeNotFoundError)
def handle_grade_not_found(request: Request, exc: GradeNotFoundError):
    return _not_found_response(exc)


@app.exception_handler(EmailAlreadyExistsError)
def handle_email_already_exists(request: Request, exc: EmailAlreadyExistsError):
    return _conflict_response(exc)


@app.exception_handler(SubjectCodeAlreadyExistsError)
def handle_subject_code_already_exists(
    request: Request, exc: SubjectCodeAlreadyExistsError
):
    return _conflict_response(exc)


@app.exception_handler(DuplicateGradeError)
def handle_duplicate_grade(request: Request, exc: DuplicateGradeError):
    return _conflict_response(exc)


@app.exception_handler(StoreError)
def handle_store_error_fallback(request: Request, exc: StoreError):
    """
    Filet de sécurité : toute sous-classe de StoreError qui n'a pas
    de handler dédié ci-dessus (par exemple si une nouvelle exception
    est ajoutée au store sans mise à jour de main.py) sera capturée
    ici et renvoyée en 500.
    """
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": f"unhandled store error: {exc}"},
    )


# ----------------------------------------------------------------------
# Inclusion des routers métier
# ----------------------------------------------------------------------
# Chaque router définit déjà son propre prefix (/api/students,
# /api/subjects, /api/grades, /api/compute) et son tag OpenAPI.
# Aucune option n'est donc passée à include_router — c'est le
# pattern recommandé par la documentation FastAPI « Bigger
# Applications » : configurer le router à sa source, l'inclure
# sans le reparamétrer ici.
# ----------------------------------------------------------------------
app.include_router(students.router)
app.include_router(subjects.router)
app.include_router(grades.router)
app.include_router(compute.router)


# ----------------------------------------------------------------------
# Endpoint racine — juste un "ping" de présence
# ----------------------------------------------------------------------
@app.get("/", tags=["meta"])
def read_root() -> dict[str, str]:
    """Renvoie un message de bienvenue et les infos basiques de l'API."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
    }


# ----------------------------------------------------------------------
# Liveness probe (Kubernetes)
# ----------------------------------------------------------------------
# Convention K8s : cet endpoint répond 200 tant que le *processus* est
# vivant. Il ne vérifie PAS les dépendances (base de données, etc.) car
# la liveness probe en K8s, si elle échoue, fait redémarrer le pod. Un
# /livez qui dépendrait de la DB ferait redémarrer le pod dès que la
# DB a un hoquet, ce qui est l'inverse du comportement souhaité.
#
# On utilise /livez (et non /healthz) car /healthz est déprécié depuis
# Kubernetes v1.16, au profit des endpoints plus spécifiques /livez et
# /readyz (cf. kubernetes.io/docs/reference/using-api/health-checks/).
# ----------------------------------------------------------------------
@app.get("/livez", tags=["meta"])
def liveness() -> dict[str, str]:
    """Liveness probe : le processus est-il vivant ?"""
    return {"status": "alive"}


# ----------------------------------------------------------------------
# Readiness probe (Kubernetes)
# ----------------------------------------------------------------------
# Convention K8s : cet endpoint répond 200 si l'app est *prête à servir
# du trafic*, 503 sinon. Ici on vérifie la connectivité PostgreSQL.
# Si la DB est injoignable, K8s retire temporairement le pod du Service
# (pas de redémarrage, juste un retrait du load-balancing) jusqu'à ce
# que la readiness redevienne OK.
# ----------------------------------------------------------------------
@app.get("/readyz", tags=["meta"])
def readiness() -> JSONResponse:
    """Readiness probe : l'app est-elle prête à accepter du trafic ?"""
    db_ok = check_database_connection()
    if db_ok:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ready", "database": "ok"},
        )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "not_ready", "database": "unreachable"},
    )