#!/usr/bin/env bash
# ============================================================
# scripts/deploy-app.sh
# ------------------------------------------------------------
# Déploiement orchestré de l'application sur le cluster kind
# `app-memoire` :
#
#   1. (optionnel --clean) supprime tout l'état précédent
#      (kubectl delete -k, plus le PVC postgres).
#   2. apply -k k8s/base/                      (namespace, CM,
#      Secret, postgres, backend, frontend).
#   3. wait postgres-0 Ready.
#   4. apply -f k8s/jobs/alembic-migrate-job.yaml.
#   5. wait db-migrate Complete.
#   6. wait backend pods Ready (les 2 réplicas).
#   7. wait frontend pod Ready.
#   8. (optionnel --seed) apply -f k8s/jobs/seed-job.yaml.
#   9. (optionnel --seed) wait db-seed Complete.
#
# Usage :
#   ./scripts/deploy-app.sh                  # apply + wait
#   ./scripts/deploy-app.sh --seed           # ... + seed
#   ./scripts/deploy-app.sh --clean          # cleanup avant
#   ./scripts/deploy-app.sh --clean --seed   # full reset
#   ./scripts/deploy-app.sh --no-wait        # apply rapide,
#                                            # ne pas attendre
#   ./scripts/deploy-app.sh --help           # aide
#
# Pré-requis :
#   - kubectl configuré sur le contexte kind-app-memoire.
#   - Images app-memoire-backend:dev et app-memoire-frontend:dev
#     déjà chargées dans les nodes via `kind load docker-image`
#     (cf. session 3 §B et commande 307 du transcript session 4).
#
# Cohérent avec :
#   - chapitre 3 sous-étape 6h du mémoire
#   - décisions des sous-étapes 6a-6g
# ============================================================

set -euo pipefail

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------
NAMESPACE="app-memoire"
KUSTOMIZATION_DIR="k8s/base"
MIGRATE_JOB_FILE="k8s/jobs/alembic-migrate-job.yaml"
SEED_JOB_FILE="k8s/jobs/seed-job.yaml"
PVC_NAME="data-postgres-0"

# Timeouts (secondes). Volontairement larges pour absorber les
# variations sur des machines lentes ou des nodes saturés.
WAIT_POSTGRES_TIMEOUT=180
WAIT_MIGRATE_TIMEOUT=300
WAIT_BACKEND_TIMEOUT=180
WAIT_FRONTEND_TIMEOUT=60
WAIT_SEED_TIMEOUT=300
CLEANUP_GRACE_PERIOD=20

# Flags par défaut.
DO_CLEAN=false
DO_SEED=false
DO_WAIT=true

# ------------------------------------------------------------
# Helpers d'affichage
# ------------------------------------------------------------
log_step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
log_info() { printf '    %s\n' "$*"; }
log_ok()   { printf '    \033[1;32m✓\033[0m %s\n' "$*"; }
log_err()  { printf '    \033[1;31m✗\033[0m %s\n' "$*" >&2; }

# Trap appelée sur tout exit non-zéro non géré.
on_error() {
    local exit_code=$?
    log_err "Le script a échoué (exit code $exit_code) à la ligne $1."
    log_err "Voir kubectl describe / kubectl logs pour diagnostic."
    exit "$exit_code"
}
trap 'on_error $LINENO' ERR

# ------------------------------------------------------------
# Aide
# ------------------------------------------------------------
print_help() {
    cat <<HELP
deploy-app.sh — déploiement orchestré sur kind app-memoire

USAGE
    ./scripts/deploy-app.sh [OPTIONS]

OPTIONS
    --clean       Supprime l'état précédent avant le déploiement
                  (kubectl delete -k, plus le PVC postgres).
                  Sans cette option, kubectl apply met à jour
                  les ressources existantes (idempotent).

    --seed        Lance le Job de seed (k8s/jobs/seed-job.yaml)
                  après que backend et frontend soient Ready.
                  Le Job utilise --reset, donc ÉCRASE les
                  données existantes pour repartir d'un état
                  déterministe (48 sujets, 50 étudiants,
                  500 notes ; empreinte L1/2024 = 11.98).

    --no-wait     N'attend pas que les pods soient Ready après
                  les apply. Utile pour observer manuellement
                  le démarrage ou pour les expérimentations
                  étape 9. Implique l'absence de --seed
                  (le Job seed nécessite que la DB soit prête).

    --help, -h    Affiche cette aide et sort.

EXEMPLES
    # Déploiement initial (DB déjà initialisée par un précédent
    # --seed) :
    ./scripts/deploy-app.sh

    # Reset complet de l'environnement (cas typique avant une
    # session d'expérimentations) :
    ./scripts/deploy-app.sh --clean --seed

    # Déploiement rapide pour debug, sans attente :
    ./scripts/deploy-app.sh --no-wait

PRÉ-REQUIS
    - Cluster kind 'app-memoire' actif.
    - kubectl configuré sur le contexte kind-app-memoire.
    - Images app-memoire-backend:dev et
      app-memoire-frontend:dev chargées dans containerd des
      nodes (kind load docker-image).

CODES DE SORTIE
    0    Déploiement complet réussi.
    1    Erreur de pré-requis ou échec d'une étape.
    2    Argument de commande invalide.

HELP
}

# ------------------------------------------------------------
# Parsing des arguments
# ------------------------------------------------------------
while [ $# -gt 0 ]; do
    case "$1" in
        --clean)   DO_CLEAN=true ;;
        --seed)    DO_SEED=true ;;
        --no-wait) DO_WAIT=false ;;
        --help|-h) print_help; exit 0 ;;
        *)
            log_err "Argument inconnu : $1"
            log_err "Voir ./scripts/deploy-app.sh --help"
            exit 2
            ;;
    esac
    shift
done

# Cohérence : --no-wait + --seed ne marche pas, le seed Job
# nécessite que postgres et la migration soient prêts.
if [ "$DO_WAIT" = "false" ] && [ "$DO_SEED" = "true" ]; then
    log_err "--no-wait est incompatible avec --seed."
    log_err "Le Job seed nécessite postgres Ready et migrations appliquées."
    exit 2
fi

# ------------------------------------------------------------
# Cadrage : se positionner dans le repo root
# ------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

log_info "Repo root : $REPO_ROOT"

# Vérification des fichiers requis.
for f in "$KUSTOMIZATION_DIR/kustomization.yaml" \
         "$MIGRATE_JOB_FILE" \
         "$SEED_JOB_FILE"; do
    if [ ! -f "$f" ]; then
        log_err "Fichier manquant : $f"
        exit 1
    fi
done

# Vérification du contexte kubectl.
CURRENT_CONTEXT="$(kubectl config current-context 2>/dev/null || echo none)"
EXPECTED_CONTEXT="kind-${NAMESPACE}"
if [ "$CURRENT_CONTEXT" != "$EXPECTED_CONTEXT" ]; then
    log_err "Contexte kubectl actuel : $CURRENT_CONTEXT"
    log_err "Contexte attendu        : $EXPECTED_CONTEXT"
    log_err "Faire : kubectl config use-context $EXPECTED_CONTEXT"
    exit 1
fi

# ------------------------------------------------------------
# Étape 0 : cleanup (optionnel)
# ------------------------------------------------------------
if [ "$DO_CLEAN" = "true" ]; then
    log_step "Cleanup de l'état précédent"

    log_info "kubectl delete -k $KUSTOMIZATION_DIR/ (avec --ignore-not-found)"
    kubectl delete -k "$KUSTOMIZATION_DIR/" \
        --ignore-not-found=true >/dev/null

    log_info "kubectl delete pvc $PVC_NAME (cascade probable)"
    kubectl delete pvc "$PVC_NAME" -n "$NAMESPACE" \
        --ignore-not-found=true >/dev/null

    log_info "Délai de grâce ($CLEANUP_GRACE_PERIOD s) pour la finalisation"
    sleep "$CLEANUP_GRACE_PERIOD"
    log_ok "Cleanup terminé"
fi

# ------------------------------------------------------------
# Étape 1 : apply de la base
# ------------------------------------------------------------
log_step "Application des manifestes de base"
log_info "kubectl apply -k $KUSTOMIZATION_DIR/"
kubectl apply -k "$KUSTOMIZATION_DIR/" >/dev/null
log_ok "Manifestes appliqués"

# ------------------------------------------------------------
# Mode --no-wait : on s'arrête là
# ------------------------------------------------------------
if [ "$DO_WAIT" = "false" ]; then
    log_step "Mode --no-wait : pas d'attente, sortie immédiate"
    log_info "Pour observer la progression :"
    log_info "  kubectl get pods -n $NAMESPACE -w"
    log_info "Pour appliquer la migration manuellement :"
    log_info "  kubectl apply -f $MIGRATE_JOB_FILE"
    exit 0
fi

# ------------------------------------------------------------
# Étape 2 : attente de postgres-0
# ------------------------------------------------------------
log_step "Attente de postgres-0 Ready"
log_info "Timeout : ${WAIT_POSTGRES_TIMEOUT}s"
kubectl wait --for=condition=Ready pod/postgres-0 \
    -n "$NAMESPACE" \
    --timeout="${WAIT_POSTGRES_TIMEOUT}s" >/dev/null
log_ok "postgres-0 Ready"

# ------------------------------------------------------------
# Étape 3 : application de la migration Alembic
# ------------------------------------------------------------
log_step "Application des migrations Alembic"
log_info "kubectl apply -f $MIGRATE_JOB_FILE"
kubectl apply -f "$MIGRATE_JOB_FILE" >/dev/null
log_info "Attente Complete (timeout : ${WAIT_MIGRATE_TIMEOUT}s)"
kubectl wait --for=condition=Complete job/db-migrate \
    -n "$NAMESPACE" \
    --timeout="${WAIT_MIGRATE_TIMEOUT}s" >/dev/null
log_ok "Migrations appliquées"

# ------------------------------------------------------------
# Étape 4 : attente du backend
# ------------------------------------------------------------
log_step "Attente des pods backend Ready"
log_info "Timeout : ${WAIT_BACKEND_TIMEOUT}s"
kubectl wait --for=condition=Ready \
    pod -l app.kubernetes.io/name=backend \
    -n "$NAMESPACE" \
    --timeout="${WAIT_BACKEND_TIMEOUT}s" >/dev/null
log_ok "Pods backend Ready"

# ------------------------------------------------------------
# Étape 5 : attente du frontend
# ------------------------------------------------------------
log_step "Attente du pod frontend Ready"
log_info "Timeout : ${WAIT_FRONTEND_TIMEOUT}s"
kubectl wait --for=condition=Ready \
    pod -l app.kubernetes.io/name=frontend \
    -n "$NAMESPACE" \
    --timeout="${WAIT_FRONTEND_TIMEOUT}s" >/dev/null
log_ok "Pod frontend Ready"

# ------------------------------------------------------------
# Étape 6 : seed (optionnel)
# ------------------------------------------------------------
if [ "$DO_SEED" = "true" ]; then
    log_step "Lancement du Job de seed (--reset, données déterministes)"
    log_info "kubectl apply -f $SEED_JOB_FILE"
    kubectl apply -f "$SEED_JOB_FILE" >/dev/null
    log_info "Attente Complete (timeout : ${WAIT_SEED_TIMEOUT}s)"
    kubectl wait --for=condition=Complete job/db-seed \
        -n "$NAMESPACE" \
        --timeout="${WAIT_SEED_TIMEOUT}s" >/dev/null
    log_ok "Seed terminé : 48 sujets, 50 étudiants, 500 notes"
fi

# ------------------------------------------------------------
# Récapitulatif final
# ------------------------------------------------------------
log_step "Déploiement terminé"
kubectl get pods -n "$NAMESPACE" \
    -o custom-columns=NAME:.metadata.name,READY:.status.containerStatuses[*].ready,STATUS:.status.phase \
    --no-headers \
    | while IFS= read -r line; do
        log_info "$line"
    done

log_ok "Application opérationnelle dans le namespace $NAMESPACE"

if [ "$DO_SEED" = "true" ]; then
    log_info ""
    log_info "Pour tester l'empreinte canary :"
    log_info "  kubectl port-forward svc/backend 8000:8000 -n $NAMESPACE"
    log_info "  curl -X POST http://localhost:8000/api/compute/promo-average \\"
    log_info "    -H 'Content-Type: application/json' \\"
    log_info "    -d '{\"cohort\":\"L1\",\"enrollment_year\":2024}'"
    log_info "  # Attendu : average = 11.98"
fi

exit 0
