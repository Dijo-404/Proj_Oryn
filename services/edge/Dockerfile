FROM python:3.12.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY packages/contracts /app/packages/contracts
COPY packages/platform_py /app/packages/platform_py
COPY services/edge /app/services/edge

RUN python -m pip install --upgrade pip==25.3 \
    && python -m pip install \
      /app/packages/contracts \
      /app/packages/platform_py \
      /app/services/edge \
    && mkdir -p /tmp/oryn-edge-snapshots \
    && chown -R 65532:65532 /tmp/oryn-edge-snapshots

WORKDIR /app/services/edge
USER 65532:65532
EXPOSE 8080
CMD ["python", "-m", "oryn_edge.main", "api"]
