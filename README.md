# Media Aggregator

Self-hosted keyword monitor for YouTube, Reddit, Bluesky, TikTok and X, with an optional
video archive. A FastAPI web app and a Python worker share one SQLite database; the UI is a
React SPA served by the web container.

## Setup

Requires Docker with Compose on an x86_64 (amd64) host. The worker image contains Google Chrome
(for TikTok) which Google only ships for x86_64, so both images are built as `linux/amd64`.

```sh
cp .env.example .env
# edit .env: set APP_PASSWORD (8+ chars) and SECRET_KEY (16+ chars), e.g.
python -c "import secrets;print(secrets.token_urlsafe(32))"
docker compose up -d --build
```

Open http://localhost:8080 and log in with `APP_PASSWORD`. Everything else (API keys, poll
intervals, archive options) is configured in the UI under Settings.

Persistent data:

- `./data` (mounted at `/data`): SQLite databases (`app.db`, `x_accounts.db`) and `cookies/`.
- `./archive` (mounted at `/archive`, override with `ARCHIVE_PATH` in `.env`): downloaded videos.

The containers run as root so they can write to host bind mounts regardless of ownership.
Do not expose port 8080 to the internet without a TLS reverse proxy in front.

## Source credentials

### YouTube API key

1. Go to https://console.cloud.google.com/ and create (or pick) a project.
2. APIs & Services > Library > enable **YouTube Data API v3**.
3. APIs & Services > Credentials > Create credentials > API key.
4. Paste it into Settings > YouTube. The free quota is 10,000 units/day; the UI shows the projected usage.

### X (Twitter) cookies

X search needs logged-in accounts. **Use a throwaway/burner account, never your main one**;
automated use can get the account suspended.

1. Log in to x.com with the burner account in a browser.
2. Open DevTools > Application (Chrome) / Storage (Firefox) > Cookies > `https://x.com`.
3. Copy the values of `auth_token` and `ct0`.
4. In Settings > X accounts, add the username and the cookie string
   `auth_token=...; ct0=...`.

Add more than one burner account to spread load and survive rate limits.

### TikTok msToken

Use a **throwaway** TikTok account.

1. Log in to tiktok.com in a browser and open DevTools > Application > Cookies > `https://www.tiktok.com`.
2. Copy the value of `msToken`.
3. Paste it into Settings > TikTok.

The worker drives real Chrome under Xvfb (`TIKTOK_HEADLESS=0`). msTokens expire; refresh it when
the TikTok source turns red.

### Cookies for archiving (optional)

For age-gated or login-only videos, export a Netscape-format cookie file from a throwaway
account (for example with a "cookies.txt" browser extension) and save it as
`data/cookies/<source>.txt` (e.g. `data/cookies/youtube.txt`, `data/cookies/tiktok.txt`).

### Reddit / Bluesky

Reddit works without credentials via the public endpoint (rate limited); for reliability create a
"script" app at https://www.reddit.com/prefs/apps and enter the client id and secret in Settings.
Bluesky needs your handle and an App Password (Bluesky Settings > App Passwords).

## Updating scrapers

Scrapers (yt-dlp, twscrape, TikTokApi, Chrome) break as the sites change. Rebuild the worker
with fresh base layers and packages:

```sh
docker compose build --pull worker
docker compose up -d worker
```

## Smoke test

`bash scripts/smoke.sh` builds the stack in an isolated compose project (`mediaagg-smoke`, temp
data dirs, generated secrets, port 18080), logs in, adds a keyword, waits for Reddit results,
checks `google-chrome --version` in the worker, and tears everything down. The Reddit step is
best-effort: it warns (but does not fail) if the network or Reddit rate limits yield nothing.

## Known limitations

- **TikTok** search is frequently blocked without a valid msToken; the source then shows red in
  the UI. Expect intermittent gaps even with a token.
- **X** needs burner accounts with cookies; accounts get rate limited or suspended.
- amd64 only (Google Chrome has no arm64 Linux build).
- Single-user: one shared password, no per-user accounts.
