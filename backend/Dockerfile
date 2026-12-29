# syntax=docker/dockerfile:1
# The API as one container, for Render (see render.yaml) or any other container host.

FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY . .
# Put the embedding model in the image, so a cold start doesn't have to download it.
ENV FASTEMBED_CACHE_PATH=/app/models
RUN uv run --no-dev python -m app.knowledge.embeddings

FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" FASTEMBED_CACHE_PATH=/app/models HF_HUB_OFFLINE=1
RUN adduser --disabled-password --gecos "" --home /app --uid 10001 appuser
WORKDIR /app
COPY --from=build --chown=appuser:appuser /app /app
USER appuser

# Bring the database up to date, load any new sample policy PDFs (about a second when there are
# none), then serve. Render sets PORT; 8000 is the local default.
# The proxy flags let uvicorn trust the host's HTTPS proxy for the client's address and scheme.
CMD ["sh", "-c", "alembic upgrade head && python -m app.knowledge.load_samples && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
