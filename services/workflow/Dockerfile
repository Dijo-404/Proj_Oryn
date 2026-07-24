FROM python:3.12.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY packages/contracts /app/packages/contracts
COPY packages/platform_py /app/packages/platform_py
COPY services/workflow /app/services/workflow

RUN python -m pip install --upgrade pip==25.3 \
    && python -m pip install \
      /app/packages/contracts \
      /app/packages/platform_py \
      /app/services/workflow

WORKDIR /app/services/workflow
USER 65532:65532
EXPOSE 8081
CMD ["python", "-m", "oryn_workflow.main", "api"]
