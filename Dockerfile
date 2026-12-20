# Jubi API image. Two stages:
#   1. builder: has uv, installs the server dependencies and Jubi into /app/.venv
#   2. runtime: a clean Python image that gets only /app/.venv copied in
#
# Build: docker build -t jubi-api .
# Run:   docker run --rm -p 8000:8000 --env-file .env jubi-api

# Both stages must use the same Python image (see the note in stage 2).
ARG PYTHON_IMAGE=python:3.14-slim


# ---------- Stage 1: builder ----------
FROM ${PYTHON_IMAGE} AS builder

# Copy the uv binary out of Astral's image. Pin the version you use locally.
COPY --from=ghcr.io/astral-sh/uv:0.12.9 /uv /bin/uv

# UV_COMPILE_BYTECODE: write .pyc files now, so startup doesn't have to.
# UV_PYTHON_DOWNLOADS=0: use this image's Python and never download another one.
ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Layer A: the dependencies only. This layer is rebuilt only when
# pyproject.toml or uv.lock changes, not on every code edit.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra server --no-install-project

# Layer B: Jubi itself. --no-editable installs it into .venv as a normal
# package (with prompt.md and the migration .sql files), so the runtime
# stage needs .venv and nothing else.
COPY src ./src
RUN uv sync --locked --no-dev --extra server --no-editable


# ---------- Stage 2: runtime ----------
FROM ${PYTHON_IMAGE} AS runtime

# Don't run as root inside the container.
RUN useradd --create-home jubi

# The venv's python is a symlink to /usr/local/bin/python3.14, which exists
# here because this stage uses the same base image as the builder.
COPY --from=builder /app/.venv /app/.venv

# Put the venv first on PATH, so "uvicorn" and "jubi-admin" are found.
# PYTHONUNBUFFERED: print logs right away, so "docker logs" shows them.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app
USER jubi

EXPOSE 8000

# Exec form (a JSON list), so uvicorn is PID 1 and gets SIGTERM from
# "docker stop". It then shuts down cleanly and lifespan closes the pool.
CMD ["uvicorn", "jubi.api.api:app", "--host", "0.0.0.0", "--port", "8000"]
