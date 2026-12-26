# syntax=docker/dockerfile:1
# The agent worker, built by LiveKit Cloud on `lk agent create` / `lk agent deploy`.
# Based on LiveKit's uv template. LiveKit Cloud adds LIVEKIT_URL, LIVEKIT_API_KEY and
# LIVEKIT_API_SECRET when it runs the container, so they are never put in the image.

FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS base
ENV PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1

FROM base AS build
# Compilers for any dependency that has to build a native extension.
RUN apt-get update && apt-get install -y gcc g++ python3-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY . .

FROM base
RUN adduser --disabled-password --gecos "" --home /app --shell /sbin/nologin --uid 10001 appuser
WORKDIR /app
COPY --from=build --chown=appuser:appuser /app /app
ENV PATH="/app/.venv/bin:$PATH"
USER appuser

# Run from src/ so `from backend import ...` finds src/backend.py.
CMD ["python", "src/agent.py", "start"]
