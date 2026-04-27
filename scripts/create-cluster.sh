#!/usr/bin/env bash
# ============================================================
# create-cluster.sh
#
# Provisions the local kind cluster used by the academic API
# thesis project. The script is idempotent : it detects an
# existing cluster of the same name and offers to recreate it
# from scratch, then loads the application images previously
# built with `docker build`.
#
# Usage:
#   ./scripts/create-cluster.sh           # interactive
#   ./scripts/create-cluster.sh --force   # recreate without prompting
#
# Requirements:
#   - Docker daemon running
#   - kind v0.31.0+ in PATH
#   - kubectl v1.30+ in PATH
#
# This script materializes step 5 of the Réalisation subsection
# of the implementation chapter (chapter 3).
# ============================================================

set -euo pipefail

CLUSTER_NAME="app-memoire"
CONFIG_FILE="$(dirname "$0")/../k8s/cluster/kind-config.yaml"
BACKEND_IMAGE="app-memoire-backend:dev"
FRONTEND_IMAGE="app-memoire-frontend:dev"
FORCE=0

# ----- argument parsing -----
for arg in "$@"; do
    case "$arg" in
        -f|--force) FORCE=1 ;;
        -h|--help)
            sed -n '2,20p' "$0"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            exit 2
            ;;
    esac
done

# ----- pre-flight checks -----
echo "==> Pre-flight checks"

if ! command -v kind >/dev/null 2>&1; then
    echo "ERROR: kind not found in PATH. Install from https://kind.sigs.k8s.io/" >&2
    exit 1
fi
if ! command -v kubectl >/dev/null 2>&1; then
    echo "ERROR: kubectl not found in PATH." >&2
    exit 1
fi
if ! docker info >/dev/null 2>&1; then
    echo "ERROR: Docker daemon is not reachable." >&2
    exit 1
fi
if [[ ! -f "$CONFIG_FILE" ]]; then
    echo "ERROR: kind config file not found at $CONFIG_FILE" >&2
    exit 1
fi

echo "    kind      : $(kind version | awk '{print $2}')"
echo "    kubectl   : $(kubectl version --client 2>/dev/null | awk '/Client Version/{print $3}')"
echo "    docker    : $(docker --version | awk '{print $3}' | tr -d ',')"
echo "    config    : $CONFIG_FILE"
echo

# ----- existing cluster handling -----
if kind get clusters 2>/dev/null | grep -qx "$CLUSTER_NAME"; then
    echo "==> Cluster '$CLUSTER_NAME' already exists."
    if [[ "$FORCE" -eq 1 ]]; then
        REPLY="y"
    else
        read -r -p "    Delete and recreate ? [y/N] " REPLY
    fi
    if [[ "$REPLY" =~ ^[Yy]$ ]]; then
        echo "    Deleting cluster..."
        kind delete cluster --name "$CLUSTER_NAME"
    else
        echo "    Aborted by user."
        exit 0
    fi
    echo
fi

# ----- cluster creation -----
echo "==> Creating cluster '$CLUSTER_NAME' (this typically takes 30-90s on a warm cache)"
kind create cluster --config "$CONFIG_FILE" --wait 5m
echo

# ----- node readiness -----
echo "==> Verifying nodes are Ready"
kubectl get nodes -L workload,database
echo

# ----- application image loading (optional) -----
echo "==> Loading application images into the cluster (skips images that don't exist locally)"
for image in "$BACKEND_IMAGE" "$FRONTEND_IMAGE"; do
    if docker image inspect "$image" >/dev/null 2>&1; then
        echo "    Loading $image ..."
        kind load docker-image "$image" --name "$CLUSTER_NAME"
    else
        echo "    Skipping $image (not found in local Docker daemon)."
    fi
done
echo

# ----- summary -----
echo "==> Cluster '$CLUSTER_NAME' is ready."
echo "    kubectl context: $(kubectl config current-context)"
echo
echo "    Next step: deploy the application manifests with"
echo "        kubectl apply -k k8s/base/   (when step 6 is complete)"