# The hosted viewer. Build from the repo's top, since the service installs archview from
# the folder above it:
#   docker build -f hosted/Dockerfile .
# Which files go into the build is decided by Dockerfile.dockerignore, beside this file.

FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.8.23 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY hosted ./hosted
WORKDIR /app/hosted
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim
RUN useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app
COPY --from=build /opt/venv /opt/venv
COPY hosted/entrypoint.sh /usr/local/bin/entrypoint.sh
# Saved maps stop at HOSTED_MAPS_GB (4 by default): the volume also holds counts and temp files.
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HOSTED_HOST=0.0.0.0 \
    HOSTED_DATA=/data
EXPOSE 8000
# Starts as root only to hand the volume to `app`, then runs the service as `app`.
ENTRYPOINT ["entrypoint.sh"]
