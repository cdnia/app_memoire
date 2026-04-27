# syntax=docker/dockerfile:1.7
#
# Multi-stage Dockerfile for the FastAPI backend of the academic API.
#
# Stage 1 (builder): installs Python dependencies into an isolated venv at
# /opt/venv. Build tools and pip cache stay confined to this stage.
#
# Stage 2 (runtime): copies the prebuilt venv and the application code into
# a minimal python:3.13-slim image. The container runs uvicorn under a
# dedicated non-root user (appuser, UID 10001) on port 8000. No build
# tools, no pip cache, no test files, no .env are present at runtime.
#
# Build: docker build -t app-memoire-backend:dev backend/
# Run:   docker run --rm -p 8000:8000 --env-file backend/.env app-memoire-backend:dev


# =============================================================================
# Stage 1: builder
# =============================================================================
FROM python:3.13-slim AS builder

# Disable Python output buffering and bytecode .pyc creation in the builder.
# .pyc files would be regenerated at runtime anyway and only pollute the
# image layers we copy from.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Create an isolated venv. Installing into a venv (rather than the system
# Python) makes the runtime stage cleaner: we can copy /opt/venv as a
# single, self-contained directory without dragging in system site-packages.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build

# Copy both requirement files first to maximize Docker layer cache reuse:
# rebuilding for an application code change does not reinstall packages.
# requirements-dev.txt is included on purpose (pytest, ruff, etc.) so the
# runtime image is also usable for in-cluster smoke tests and lint checks.
# This is a deliberate dev/experimentation trade-off; a leaner production
# image would only install requirements.txt.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

# =============================================================================
# Stage 2: runtime
# =============================================================================
FROM python:3.13-slim AS runtime

# Same Python runtime hygiene flags as in the builder, applied to the
# runtime interpreter so containers don't accumulate .pyc clutter.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Create a non-root user with an explicit UID. UIDs above 10000 avoid
# collisions with system accounts on the host and align with the
# securityContext.runAsNonRoot policy applied in Kubernetes (step 6).
RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --no-create-home --shell /sbin/nologin appuser

# Copy the prebuilt venv from the builder stage. No pip, no compilers, no
# build artefacts beyond the installed packages reach the runtime image.
COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

# Copy the application source. The .dockerignore at backend/.dockerignore
# keeps tests/, .env, .venv/ and __pycache__/ out of this layer.
COPY app/ app/
COPY alembic/ alembic/
COPY alembic.ini ./
COPY scripts/ scripts/

# Hand ownership to the non-root user so it can read its own code.
RUN chown -R appuser:appuser /app

USER appuser

# Document the port; actual port publication is controlled by docker run -p
# or by the Kubernetes Service. EXPOSE is metadata only.
EXPOSE 8000

# uvicorn launches the FastAPI app. --host 0.0.0.0 is required inside a
# container so the process listens on the container's external interface,
# not just on its loopback. Workers stay at 1: horizontal scaling is the
# job of the Kubernetes Deployment (step 6) and the autoscalers (step 9),
# not of the in-container worker pool.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]