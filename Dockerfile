# Build stage
FROM python:3.13-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /bin/uv

WORKDIR /app

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# Install dependencies separately for layer caching
COPY pyproject.toml uv.lock ./
# uv validates all workspace manifests, even when --no-dev skips the console.
COPY infra/pyproject.toml infra/
COPY tui/pyproject.toml tui/

RUN uv sync --locked --no-dev --group aws --no-install-project

# Install the application
COPY README.md ./
COPY src/ ./src/

RUN uv sync --locked --no-dev --group aws --no-editable


# Runtime stage
FROM python:3.13-slim AS runtime

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app

COPY --from=builder /app/.venv /app/.venv

COPY alembic.ini ./
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/

COPY infra/certs/rds-global-bundle.pem /app/certs/rds-global-bundle.pem

USER app

EXPOSE 8000

CMD ["uvicorn", "power_grid_management.main:app", "--host", "0.0.0.0", "--port", "8000"]
