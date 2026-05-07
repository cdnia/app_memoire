#!/usr/bin/env bash
# scripts/deploy-observability.sh
# ============================================================================
# Idempotent deployment of the full observability stack — chapter 3 § step 7k.
#
# Purpose
# -------
# Reproduce in one command the complete observability stack built incrementally
# in sub-steps 7a-7j (commits 39fe34c through c5ebad3). Allows anyone with
# this repository, a working kind cluster, kubectl and Helm to obtain the
# same observability environment described in the thesis chapter 3.
#
# Reproducibility is an academic requirement: the thesis chapter 3 §3.1.4
# (Réalisation) must be reproducible by the jury without manual intervention.
#
# Idempotence
# -----------
# Every operation is declarative: kubectl apply (vs. create) and helm upgrade
# --install (vs. helm install). Re-running this script on an already-deployed
# cluster is safe — Helm will compute the diff and apply only what changed,
# kubectl apply will keep the existing object if its spec is unchanged.
#
# Prerequisites
# -------------
# 1. A working kind cluster named "app-memoire" (k8s/cluster/kind-config.yaml).
# 2. The application deployed in namespace app-memoire (scripts/deploy.sh).
# 3. kubectl, helm, docker available in PATH.
# 4. Worker 3 labelled workload=observability (set by k8s/cluster/kind-config
#    .yaml lines 69-72).
#
# Argument handling
# -----------------
# No arguments. The script does everything end-to-end.
# To inspect what would be done without applying, the operator can run any
# helm/kubectl command of this script with --dry-run or --dry-run=client.
#
# Cross-references
# ----------------
# * Decisions D49-D56 of session 5 sub-step 7k.
# * Sub-step 7l (next) will provide an undeploy script if needed.
# ============================================================================

set -euo pipefail

# ----------------------------------------------------------------------------
# ANSI colour codes (zsh/bash compatible without external dependencies)
# ----------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'  # No Colour

step()  { printf "${BLUE}[7%s] %s${NC}\n" "$1" "$2"; }
ok()    { printf "${GREEN}    ✓ %s${NC}\n" "$1"; }
warn()  { printf "${YELLOW}    ⚠ %s${NC}\n" "$1"; }
fatal() { printf "${RED}    ✗ %s${NC}\n" "$1"; exit 1; }

# ----------------------------------------------------------------------------
# Find repo root: this script must run from anywhere inside the repo.
# ----------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OBS_DIR="${REPO_ROOT}/k8s/observability"
CHARTS_DIR="${OBS_DIR}/charts"

cd "${REPO_ROOT}"

# ============================================================================
# Pre-flight checks
# ============================================================================
step "PRE" "Pre-flight checks"

# Tools
for cmd in kubectl helm docker; do
  command -v "${cmd}" >/dev/null 2>&1 || fatal "${cmd} not found in PATH"
done
ok "kubectl, helm, docker available"

# Cluster reachability
kubectl cluster-info >/dev/null 2>&1 || \
  fatal "kubectl cannot reach the cluster — is the kind cluster running?"
ok "Cluster reachable"

# Application namespace prerequisite
kubectl get namespace app-memoire >/dev/null 2>&1 || \
  fatal "Namespace 'app-memoire' missing — run scripts/deploy.sh first"
ok "Namespace app-memoire present (application deployed)"

# Charts vendored
for chart in \
    "kube-prometheus-stack-84.4.0.tgz" \
    "loki-13.5.0.tgz" \
    "alloy-1.8.0.tgz" \
    "prometheus-postgres-exporter-7.5.2.tgz"; do
  test -f "${CHARTS_DIR}/${chart}" || fatal "Chart missing: ${CHARTS_DIR}/${chart}"
done
ok "All 4 vendored Helm charts present"

# ============================================================================
# 7b — Namespace monitoring
# ============================================================================
step "b" "Create namespace monitoring"
kubectl apply -f "${OBS_DIR}/00-namespace.yaml"
ok "Namespace monitoring ready"

# ============================================================================
# 7d / 7e — kube-prometheus-stack (Prometheus + Grafana + Operator + sidecars)
# ============================================================================
# Must be installed FIRST: it bundles the ServiceMonitor / PodMonitor CRDs that
# the next steps depend on. --wait blocks until all Pods become Ready.
# Timeout 10m is generous: first install pulls images and bootstraps PVCs.
step "d/e" "Helm upgrade --install kube-prometheus-stack"
helm upgrade --install kps "${CHARTS_DIR}/kube-prometheus-stack-84.4.0.tgz" \
  --namespace monitoring \
  --values "${OBS_DIR}/kube-prometheus-stack-values.yaml" \
  --wait \
  --timeout 10m
ok "kube-prometheus-stack ready"

# ============================================================================
# 7h — postgres-exporter (must be after kps for ServiceMonitor CRD)
# ============================================================================
step "h" "Helm upgrade --install postgres-exporter"
helm upgrade --install pgexp "${CHARTS_DIR}/prometheus-postgres-exporter-7.5.2.tgz" \
  --namespace monitoring \
  --values "${OBS_DIR}/postgres-exporter-values.yaml" \
  --wait \
  --timeout 5m
ok "postgres-exporter ready"

# ============================================================================
# 7i-1 — Loki (must be ready before the datasource ConfigMap)
# ============================================================================
step "i-1" "Helm upgrade --install Loki (SingleBinary)"
helm upgrade --install loki "${CHARTS_DIR}/loki-13.5.0.tgz" \
  --namespace monitoring \
  --values "${OBS_DIR}/loki-values.yaml" \
  --wait \
  --timeout 5m
ok "Loki ready"

# ============================================================================
# 7i-2 — Alloy (DaemonSet, log collector pushing to Loki)
# ============================================================================
step "i-2" "Helm upgrade --install Grafana Alloy"
helm upgrade --install alloy "${CHARTS_DIR}/alloy-1.8.0.tgz" \
  --namespace monitoring \
  --values "${OBS_DIR}/alloy-values.yaml" \
  --wait \
  --timeout 5m
ok "Alloy ready"

# ============================================================================
# 7f — ServiceMonitor backend (CRD now available)
# ============================================================================
step "f" "Apply ServiceMonitor backend"
kubectl apply -f "${OBS_DIR}/20-servicemonitor-backend.yaml"
ok "ServiceMonitor backend applied"

# ============================================================================
# 7g — ServiceMonitor frontend
# ============================================================================
step "g" "Apply ServiceMonitor frontend"
kubectl apply -f "${OBS_DIR}/21-servicemonitor-frontend.yaml"
ok "ServiceMonitor frontend applied"

# ============================================================================
# 7i-3 — Grafana datasource Loki ConfigMap
# ============================================================================
step "i-3" "Apply Grafana datasource Loki ConfigMap"
kubectl apply -f "${OBS_DIR}/30-grafana-datasource-loki.yaml"
ok "Datasource Loki ConfigMap applied"

# ============================================================================
# 7j — Grafana custom dashboard ConfigMap (13 panels)
# ============================================================================
step "j" "Apply Grafana dashboard 'App Mémoire — Vue d'ensemble'"
kubectl apply -f "${OBS_DIR}/40-grafana-dashboard-app-memoire.yaml"
ok "Custom dashboard ConfigMap applied"

# ============================================================================
# Final wait — every Pod in the monitoring namespace must be Ready
# ============================================================================
# This catches the case where Helm wait succeeded for individual releases but
# a slow-starting Pod (sidecar reconciliation, PVC mount) still needs a moment
# to converge. Timeout 5m is a hard cap; the typical wait is < 30 s.
step "FIN" "Wait for all monitoring Pods to be Ready"
kubectl wait --for=condition=Ready pods -n monitoring --all --timeout=5m
ok "All monitoring Pods Ready"

# ============================================================================
# Summary
# ============================================================================
printf "\n${GREEN}═══════════════════════════════════════════════════════════════${NC}\n"
printf "${GREEN}  Observability stack deployed successfully${NC}\n"
printf "${GREEN}═══════════════════════════════════════════════════════════════${NC}\n\n"
echo "Next steps:"
echo "  - Port-forward Grafana:    kubectl port-forward -n monitoring svc/kps-grafana 3001:80"
echo "  - Port-forward Prometheus: kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090"
echo "  - Open dashboard:          http://localhost:3001/d/app-memoire-overview"
echo "                             (admin / memoire-m2-2026)"
echo
