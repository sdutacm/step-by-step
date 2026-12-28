# syntax=docker/dockerfile:1
#
# Step-by-Step images.
#   --target app  : FastAPI backend (also runs alembic / seed scripts / the crawler worker)
#   --target web  : nginx serving the built Vue SPA and reverse-proxying /api/ to `app`

# ---------- Stage 1: build the Vue SPA ----------
FROM node:22-alpine AS frontend-build
WORKDIR /build
RUN npm install -g pnpm@11.28.5
# Dependencies first so source edits don't invalidate the install layer.
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---------- Stage 2: Python runtime (shared by app / worker / migrate) ----------
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# Third-party deps first; only pyproject.toml / uv.lock changes invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md alembic.ini ./
COPY src/ src/
COPY alembic/ alembic/
COPY steps/ steps/
# Installs the project itself (editable) so `app` and `remote` are importable.
RUN uv sync --frozen --no-dev

# COPY keeps host file modes; some editors write 0600 files, which the non-root user can't read.
RUN chmod -R u=rwX,go=rX /app \
    && groupadd --system app && useradd --system --gid app --home-dir /app app
USER app
EXPOSE 8000

# Single process on purpose: SSE subscribers and verdict pollers live in process memory
# (src/app/services/judge.py). Never add --workers or run replicas behind a load balancer.
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", \
     "--no-access-log"]

# ---------- Stage 3: nginx for the SPA + API reverse proxy ----------
FROM nginx:1.29-alpine AS web
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend-build /build/dist /usr/share/nginx/html
EXPOSE 80
