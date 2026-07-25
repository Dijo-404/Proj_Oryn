# syntax=docker/dockerfile:1
# Generation Service — Oryn media pipeline
# Multi-stage build: builder installs all deps; runtime is slim.

FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy monorepo packages first (cached layer)
COPY packages/contracts /build/packages/contracts
COPY packages/platform_py /build/packages/platform_py

# Copy service source
COPY services/generation /build/services/generation

RUN pip install --no-cache-dir \
        /build/packages/contracts \
        /build/packages/platform_py \
        /build/services/generation

# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffprobe \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy service source for alembic and config files
COPY services/generation /app
WORKDIR /app

# Non-root user
RUN useradd -r -u 1001 oryn && chown -R oryn /app
USER oryn

# Default: run script worker. Override with --queue argument.
ENTRYPOINT ["python", "-m", "oryn_generation.main"]
CMD ["--queue", "script"]
