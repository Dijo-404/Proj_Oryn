# syntax=docker/dockerfile:1
# Assembly Service — Oryn media pipeline
# Requires ffmpeg and ffprobe at runtime.

FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY packages/contracts /build/packages/contracts
COPY packages/platform_py /build/packages/platform_py
COPY services/assembly /build/services/assembly

RUN pip install --no-cache-dir \
        /build/packages/contracts \
        /build/packages/platform_py \
        /build/services/assembly

# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

# Install ffmpeg and ffprobe (required for P2-11 and P2-12)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY services/assembly /app
WORKDIR /app

RUN useradd -r -u 1001 oryn && chown -R oryn /app
USER oryn

ENTRYPOINT ["python", "-m", "oryn_assembly.main"]
