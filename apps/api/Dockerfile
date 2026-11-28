# =========================================================================
# Multi-stage Dockerfile for FastAPI Application
# =========================================================================

# Base stage with common dependencies
FROM python:3.11-slim as base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_VERSION=1.8.2 \
    POETRY_HOME="/opt/poetry" \
    POETRY_VENV="/opt/poetry-venv"

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
RUN python -m venv $POETRY_VENV && \
    $POETRY_VENV/bin/pip install poetry==$POETRY_VERSION && \
    ln -s $POETRY_VENV/bin/poetry /usr/local/bin/poetry

WORKDIR /app

# Copy dependency files
COPY pyproject.toml poetry.lock* ./

# =========================================================================
# Development stage
# =========================================================================
FROM base as development

ENV POETRY_VIRTUALENVS_CREATE=false

RUN poetry install --no-interaction --no-root --with dev,test

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000 --reload --workers 1"]

# =========================================================================
# Builder stage
# =========================================================================
FROM base as builder

ENV POETRY_VIRTUALENVS_CREATE=false

RUN poetry install --no-interaction --no-root --only main

COPY . .

RUN poetry build --format wheel

# =========================================================================
# Production stage
# =========================================================================
FROM python:3.11-slim as production

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash app

WORKDIR /app

COPY --from=builder /app/dist/*.whl ./
COPY --from=builder /app/alembic.ini ./
COPY --from=builder /app/migrations ./migrations

RUN pip install --no-cache-dir *.whl && rm *.whl

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["sh", "-c", "alembic upgrade head && gunicorn main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 --timeout 120 --keep-alive 5 --max-requests 1000 --max-requests-jitter 100"]