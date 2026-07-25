FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY packages/contracts /build/packages/contracts
COPY packages/platform_py /build/packages/platform_py
COPY services/generation /build/services/generation

RUN pip install --no-cache-dir \
        /build/packages/contracts \
        /build/packages/platform_py \
        /build/services/generation

FROM python:3.12-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY services/generation /app
WORKDIR /app

RUN useradd -r -u 1001 oryn && chown -R oryn /app
USER oryn

ENTRYPOINT ["python", "-m", "oryn_generation.main"]
CMD ["--queue", "script"]
