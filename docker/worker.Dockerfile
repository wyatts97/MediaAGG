# Build context: repository root (see docker-compose.yml)
FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DEBIAN_FRONTEND=noninteractive

# ffmpeg for yt-dlp merging; libatomic1 for Playwright's bundled node; xvfb+xauth so Chrome can run headed (TikTok);
# Google Chrome stable (x86_64 only) from Google's signed apt repo.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg ffmpeg xvfb xauth libatomic1 \
 && install -d -m 0755 /etc/apt/keyrings \
 && curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /etc/apt/keyrings/google-chrome.gpg \
 && echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends google-chrome-stable \
 && apt-get purge -y --auto-remove gnupg \
 && rm -rf /var/lib/apt/lists/*

# Playwright Python package only (pulled in by the backend); drives the system
# Chrome, so no `playwright install`.
COPY backend /tmp/backend
RUN pip install --no-cache-dir /tmp/backend && rm -rf /tmp/backend

ENV DATA_DIR=/data ARCHIVE_DIR=/archive TIKTOK_HEADLESS=0
# Runs as root (bind-mount ownership is host-defined; Chrome sandbox is off by
# default in Playwright, which is required for root).
COPY docker/worker-entrypoint.sh /usr/local/bin/worker-entrypoint
RUN sed -i 's/\r$//' /usr/local/bin/worker-entrypoint && chmod +x /usr/local/bin/worker-entrypoint
CMD ["worker-entrypoint"]
