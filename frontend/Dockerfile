# syntax=docker/dockerfile:1.7
#
# Multi-stage Dockerfile for the React/Vite frontend of the academic API.
#
# Stage 1 (builder): node:24-alpine compiles the SPA via `vite build` into
# a dist/ folder. Build-time variables (VITE_*) are injected through ARG
# and become baked into the produced JavaScript. node_modules and source
# files stay confined to this stage.
#
# Stage 2 (runtime): static-web-server (SWS) serves the static dist/ on
# port 8080 as the non-root sws user that ships with the alpine image.
# SWS exposes a Prometheus /metrics endpoint and a /health endpoint
# natively, plus implements SPA fallback to index.html via --page-fallback.
# The whole runtime image is around 10 MB.
#
# Build: docker build \
#          --build-arg VITE_API_URL=http://127.0.0.1:8000 \
#          -t app-memoire-frontend:dev frontend/
# Run:   docker run --rm -p 8080:8080 app-memoire-frontend:dev


# =============================================================================
# Stage 1: builder (Node.js 24 LTS)
# =============================================================================
# node:24-alpine is the Active LTS line as of October 2025; LTS coverage
# extends to April 2028, well beyond the project's lifecycle. Alpine cuts
# the builder image from ~400 MB (node:24) to ~150 MB without losing any
# functionality required by Vite 8 (Rolldown).
FROM node:24-alpine AS builder

WORKDIR /build

# Copy lockfile material first so npm ci can be cached as long as the
# dependency set is unchanged. Editing application source under src/
# does not invalidate this layer.
COPY package.json package-lock.json ./

# npm ci is the deterministic counterpart of npm install: it errors out
# if package.json and package-lock.json disagree, and it does not write
# back to package-lock.json. That property matters for reproducible builds
# tracked in step 8 (CI/CD) where a divergence would silently change the
# bundle pushed to GHCR.
RUN npm ci

# Now copy the rest of the source. Anything excluded by .dockerignore
# (notably node_modules/ and dist/) does not transit through this layer.
COPY . .

# Build-time injection of the API URL. Vite reads import.meta.env.VITE_*
# at build time and substitutes the value into the generated JS bundle.
# Default is the dev value; CI overrides it via --build-arg to point
# the production image at the cluster-internal Kubernetes Service.
ARG VITE_API_URL=http://127.0.0.1:8000
ENV VITE_API_URL=${VITE_API_URL}

# Produce the static SPA into /build/dist.
RUN npm run build


# =============================================================================
# Stage 2: runtime (static-web-server, alpine variant)
# =============================================================================
# joseluisq/static-web-server:2-alpine ships a non-root sws user out of
# the box, so we don't need to recreate one ourselves. The base image is
# under 10 MB. The :2 tag pins the v2 line; we avoid :latest because new
# major versions could introduce breaking CLI changes.
FROM joseluisq/static-web-server:2-alpine AS runtime

# Copy the built SPA from the builder stage. /public is the SERVER_ROOT
# default expected by SWS.
COPY --from=builder --chown=sws:sws /build/dist /public

# SWS configuration via environment variables (equivalent to CLI flags
# but more readable when overriden in Kubernetes manifests in step 6).
#
# SERVER_HOST=:: means dual-stack listen on all interfaces (IPv4+IPv6).
# SERVER_PORT=8080 keeps the unprivileged port that lets the sws user
#   bind without CAP_NET_BIND_SERVICE.
# SERVER_ROOT=/public matches the COPY target above.
# SERVER_FALLBACK_PAGE points to index.html so any client-side route
#   (React Router) is resolved by serving the SPA shell with status 200.
#   Without this, refreshing /students would yield a 404.
# SERVER_LOG_LEVEL=info gives the right balance: enough visibility for
#   debugging during the experiments, not so verbose that Loki ingestion
#   in step 7 gets flooded.
# SERVER_HEALTH=true activates the GET/HEAD /health endpoint that K8s
#   liveness/readiness probes will hit in step 6. Returns 200 with no
#   body and no log entry, so probe traffic does not pollute access logs.
# SERVER_METRICS=true activates the Prometheus /metrics endpoint
#   (HTTP request counts, latency histograms, connection tracking) that
#   the observability stack of step 7 will scrape.
# SERVER_COMPRESSION=true enables on-demand gzip/brotli/zstd compression
#   negotiated via the client's Accept-Encoding header.
ENV SERVER_HOST=:: \
    SERVER_PORT=8080 \
    SERVER_ROOT=/public \
    SERVER_FALLBACK_PAGE=/public/index.html \
    SERVER_LOG_LEVEL=info \
    SERVER_HEALTH=true \
    SERVER_METRICS=true \
    SERVER_COMPRESSION=true

# Switch to the non-root user that the alpine variant provides. Step 6
# Kubernetes Deployment will additionally enforce runAsNonRoot: true and
# runAsUser: <UID of sws> via securityContext.
USER sws

# Document the unprivileged port. Effective port publication is the
# responsibility of `docker run -p` in dev or of the Kubernetes Service
# in step 6.
EXPOSE 8080

# The base image already has the right ENTRYPOINT (the sws binary), so
# no CMD override is needed. SWS will pick up its configuration from
# the environment variables set above.