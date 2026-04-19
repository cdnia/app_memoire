"""
Point d'entrée de l'application FastAPI.

Ce module instancie l'application, configure l'instrumentation Prometheus
(conditionnelle) et expose les endpoints transverses : accueil, liveness
probe et readiness probe. Les routers métier (students, grades, compute)
seront inclus ici au fur et à mesure de leur création.

Ce fichier s'inscrit dans l'étape 1 du chapitre 3 du mémoire :
« Développement du back-end (FastAPI) ».
"""
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import get_settings
from app.database import check_database_connection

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