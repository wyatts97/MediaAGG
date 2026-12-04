#!/usr/bin/env bash
# End-to-end smoke test: builds the images, brings the stack up in an isolated
# compose project with temp data/archive dirs and a generated .env, exercises
# the API, then tears everything down. Nothing is written into the repo.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT="${SMOKE_PORT:-18080}"
BASE="http://localhost:${PORT}"
TMP="$(mktemp -d)"
mkdir -p "$TMP/data" "$TMP/archive"
PASSWORD="smoke-$(date +%s)-pw"
PY="$(command -v python3 >/dev/null 2>&1 && python3 -c "" 2>/dev/null && echo python3 || echo python)"
SECRET="$($PY -c 'import secrets;print(secrets.token_urlsafe(32))')"
cat > "$TMP/.env" <<ENV
APP_PASSWORD=${PASSWORD}
SECRET_KEY=${SECRET}
ENV

export WEB_PORT="$PORT"
export DATA_PATH="$TMP/data"
export ARCHIVE_PATH="$TMP/archive"
export ENV_FILE="$TMP/.env"
DC=(docker compose -p mediaagg-smoke --env-file "$TMP/.env")
JAR="$TMP/cookies.txt"

cleanup() {
  status=$?
  if [ $status -ne 0 ]; then
    echo "--- smoke FAILED (exit $status); recent logs ---"
    "${DC[@]}" logs --tail 40 2>&1 || true
  fi
  "${DC[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  # containers run as root and may have written root-owned files; best effort
  rm -rf "$TMP" 2>/dev/null || true
  exit $status
}
trap cleanup EXIT

echo "==> building and starting"
"${DC[@]}" up -d --build

echo "==> waiting for web (GET /api/sources -> 401)"
up=0
for _ in $(seq 1 60); do
  code="$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' "$BASE/api/sources" || true)"
  if [ "$code" = "401" ]; then up=1; break; fi
  sleep 2
done
[ "$up" = 1 ] || { echo "web never returned 401"; exit 1; }
echo "web is up"
curl -s --max-time 15 "$BASE/" | grep -qi '<div id="root"' || { echo "SPA index not served at /"; exit 1; }
echo "SPA served at /"

echo "==> login"
code="$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' -c "$JAR" -H 'Content-Type: application/json' \
  -d "{\"password\":\"${PASSWORD}\"}" "$BASE/api/login")"
[ "$code" = "204" ] || { echo "login returned $code"; exit 1; }

echo "==> add keyword 'test'"
code="$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' -b "$JAR" -H 'Content-Type: application/json' \
  -d '{"text":"test"}' "$BASE/api/keywords")"
[ "$code" = "201" ] || { echo "keyword create returned $code"; exit 1; }

echo "==> reddit poll interval = 1 minute"
code="$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' -b "$JAR" -X PATCH -H 'Content-Type: application/json' \
  -d '{"poll_interval_min.reddit":1}' "$BASE/api/settings")"
[ "$code" = "200" ] || { echo "settings patch returned $code"; exit 1; }

echo "==> waiting up to 3 min for reddit items"
count=0
for _ in $(seq 1 36); do
  count="$(curl -s --max-time 15 -b "$JAR" "$BASE/api/items?source=reddit" \
    | $PY -c 'import sys,json;print(len(json.load(sys.stdin)["items"]))' 2>/dev/null || echo 0)"
  [ "${count:-0}" -ge 1 ] && break
  sleep 5
done
if [ "${count:-0}" -ge 1 ]; then
  echo "reddit items: $count"
else
  echo "WARNING: reddit returned 0 items in 3 min (network/rate limit?) - best-effort step not satisfied"
fi

echo "==> chrome in worker image"
out="$("${DC[@]}" exec -T worker google-chrome --version)"
echo "$out"
case "$out" in *"Google Chrome"*) ;; *) echo "unexpected chrome output"; exit 1;; esac

echo "==> smoke OK"
