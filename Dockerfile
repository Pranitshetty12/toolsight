FROM node:24-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app/engine
COPY engine/pyproject.toml engine/uv.lock engine/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
COPY engine/ ./
RUN uv sync --frozen --no-dev --no-cache
COPY data/features /app/data/features
COPY data/sources /app/data/sources
COPY --from=web /web/dist /app/web/dist
RUN useradd --system app && mkdir -p /app/web/public && ln -s /app/web/dist/data /app/web/public/data
USER app
EXPOSE 8000
CMD [".venv/bin/secondlook", "serve", "--host", "0.0.0.0"]
