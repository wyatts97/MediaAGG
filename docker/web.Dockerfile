# Build context: repository root (see docker-compose.yml)
FROM node:20 AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY backend /tmp/backend
RUN pip install --no-cache-dir /tmp/backend && rm -rf /tmp/backend

# app.main serves <app.main.__file__>/../../../frontend/dist. With a
# non-editable install that resolves next to site-packages, so put dist there.
COPY --from=frontend /app/dist /tmp/dist
RUN set -e; \
    target="$(python -c 'import app.main as m; print(m.DIST)')"; \
    mkdir -p "$(dirname "$target")"; mv /tmp/dist "$target"; \
    test -f "$target/index.html"; \
    python -c 'import app.main as m; assert m.DIST.is_dir()'

ENV DATA_DIR=/data ARCHIVE_DIR=/archive
EXPOSE 8080
# 401 from /api/sources means the app is up (it requires login).
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD ["python", "-c", "import urllib.request, urllib.error, sys\ntry:\n    urllib.request.urlopen('http://127.0.0.1:8080/api/sources', timeout=4)\nexcept urllib.error.HTTPError as e:\n    sys.exit(0 if e.code == 401 else 1)\nexcept Exception:\n    sys.exit(1)"]
# Runs as root: /data and /archive are host bind mounts whose ownership is
# not known at build time; root avoids permission failures on any host.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
