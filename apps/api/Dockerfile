# =========================================================================
# Multi-stage Dockerfile for FastAPI Application
# =========================================================================

# Base stage with common dependencies
FROM python:3.11-slim as base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# =========================================================================
# Development stage
# =========================================================================
FROM base as development

# Install main dependencies with pip (quoted to avoid shell redirection)
RUN pip install --no-cache-dir \
    "fastapi>=0.109.0,<0.110.0" \
    "uvicorn[standard]>=0.27.0,<0.28.0" \
    "gunicorn>=21.2.0,<22.0.0" \
    "psycopg[pool,binary]>=3.1.18,<3.2.0" \
    "sqlalchemy>=2.0.25,<2.1.0" \
    "alembic>=1.13.0,<1.14.0" \
    "pydantic>=2.5.3,<3.0.0" \
    "pydantic-settings>=2.1.0,<3.0.0" \
    "pydantic-extra-types>=2.4.0,<3.0.0" \
    "python-dotenv>=1.0.0,<2.0.0" \
    "httpx>=0.26.0" \
    "aiohttp>=3.9.0,<4.0.0" \
    "atproto>=0.0.59,<1.0.0" \
    "redis>=5.0.0,<6.0.0" \
    "nats-py>=2.7.0,<3.0.0" \
    "prometheus-client>=0.19.0,<0.20.0" \
    "opentelemetry-api" \
    "opentelemetry-sdk" \
    "opentelemetry-instrumentation-fastapi" \
    "opentelemetry-instrumentation-psycopg" \
    "opentelemetry-instrumentation-redis" \
    "opentelemetry-instrumentation-httpx" \
    "opentelemetry-exporter-otlp" \
    "python-json-logger>=2.0.7,<3.0.0" \
    "structlog>=24.1.0,<25.0.0" \
    "tenacity>=8.2.3,<9.0.0" \
    "python-multipart>=0.0.6,<0.1.0" \
    "email-validator>=2.1.0,<3.0.0" \
    "pyjwt>=2.8.0,<3.0.0" \
    "passlib[bcrypt]>=1.7.4,<2.0.0" \
    "cryptography>=41.0.0,<42.0.0" \
    "apscheduler>=3.10.0,<4.0.0" \
    "clickhouse-connect>=0.6.0,<1.0.0" \
    "google-ads>=25.0.0,<26.0.0" \
    "facebook-business>=20.0.0,<21.0.0" \
    "tiktok-business-api>=1.0.0,<2.0.0" \
    "linkedin-api>=0.1.0,<0.2.0" \
    "python-telegram-bot>=21.0.0,<22.0.0" \
    "instagram-private-api>=1.6.0,<2.0.0"

# Install dev dependencies directly with pip (quoted to avoid shell redirection)
RUN pip install --no-cache-dir \
    "pytest>=7.4.0,<8.0.0" \
    "pytest-asyncio>=0.21.0,<0.22.0" \
    "pytest-cov>=4.1.0,<5.0.0" \
    "pytest-mock>=3.12.0,<4.0.0" \
    "pytest-xdist>=3.5.0,<4.0.0" \
    "httpx>=0.26.0" \
    "faker>=20.1.0" \
    "black>=23.12.0,<24.0.0" \
    "isort>=5.13.0,<6.0.0" \
    "ruff>=0.1.0,<0.2.0" \
    "mypy>=1.8.0" \
    "pre-commit>=3.6.0,<4.0.0"

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000 --reload --workers 1"]

# =========================================================================
# Builder stage
# =========================================================================
FROM base as builder

# Install main dependencies with pip (quoted to avoid shell redirection)
RUN pip install --no-cache-dir \
    "fastapi>=0.109.0,<0.110.0" \
    "uvicorn[standard]>=0.27.0,<0.28.0" \
    "gunicorn>=21.2.0,<22.0.0" \
    "psycopg[pool,binary]>=3.1.18,<3.2.0" \
    "sqlalchemy>=2.0.25,<2.1.0" \
    "alembic>=1.13.0,<1.14.0" \
    "pydantic>=2.5.3,<3.0.0" \
    "pydantic-settings>=2.1.0,<3.0.0" \
    "pydantic-extra-types>=2.4.0,<3.0.0" \
    "python-dotenv>=1.0.0,<2.0.0" \
    "httpx>=0.26.0" \
    "aiohttp>=3.9.0,<4.0.0" \
    "atproto>=0.0.59,<1.0.0" \
    "redis>=5.0.0,<6.0.0" \
    "nats-py>=2.7.0,<3.0.0" \
    "prometheus-client>=0.19.0,<0.20.0" \
    "opentelemetry-api" \
    "opentelemetry-sdk" \
    "opentelemetry-instrumentation-fastapi" \
    "opentelemetry-instrumentation-psycopg" \
    "opentelemetry-instrumentation-redis" \
    "opentelemetry-instrumentation-httpx" \
    "opentelemetry-exporter-otlp" \
    "python-json-logger>=2.0.7,<3.0.0" \
    "structlog>=24.1.0,<25.0.0" \
    "tenacity>=8.2.3,<9.0.0" \
    "python-multipart>=0.0.6,<0.1.0" \
    "email-validator>=2.1.0,<3.0.0" \
    "pyjwt>=2.8.0,<3.0.0" \
    "passlib[bcrypt]>=1.7.4,<2.0.0" \
    "cryptography>=41.0.0,<42.0.0"

COPY . .

RUN pip wheel --no-cache-dir --wheel-dir /app/dist .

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