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
4. In Settings > X, enter the username and paste each value into its own box
   (`auth_token value`, `ct0 value`). Paste just the values; a stray `auth_token=` or `;` is
   stripped for you.

Add more than one burner account to spread load and survive rate limits.

Only original posts with a video are collected (no text or photo posts, replies or retweets), and
they play directly in the web UI from X's video file.

### TikTok msToken

Use a **throwaway** TikTok account.

TikTok search generally needs a logged-in session (the `sessionid` cookie), not just an msToken:

1. Log in to tiktok.com in a browser (a throwaway account is safest).
2. Export the tiktok.com cookies in any of these forms: a Netscape `cookies.txt` (e.g. from a
   "Get cookies.txt" extension; paste the whole file), the `Cookie:` request header from
   DevTools > Network on any tiktok.com request, or a JSON export from a cookie-editor extension.
3. Paste them into Settings > TikTok > "TikTok cookies", save, and press **Test TikTok**.

TikTok videos play inside the web UI: on Play the web container downloads the video with yt-dlp
into `data/stream-cache/` (files are removed after a day) and streams it, falling back to TikTok's
Embed Player if that fails. Archived videos play from the archive.

The separate msToken field is only needed if your cookies don't include `msToken`. The worker
drives real Chrome under Xvfb (`TIKTOK_HEADLESS=0`). Cookies expire; copy them again when the
TikTok source turns red.

### Cookies for archiving (optional)

For age-gated or login-only videos, export a Netscape-format cookie file from a throwaway
account (for example with a "cookies.txt" browser extension) and save it as
`data/cookies/<source>.txt` (e.g. `data/cookies/youtube.txt`, `data/cookies/tiktok.txt`).

### Reddit

Reddit credentials are **optional**. With the client id and secret left blank, the worker uses
Reddit's public search endpoint (`www.reddit.com/search.json`). That needs no account, but Reddit
rate limits it and refuses it from some networks (you'll see `reddit http 403` or `429`). Use the
**Test Reddit** button in Settings to see whether it works from your server before trying anything
else.

If the public endpoint is refused, you need Data API credentials. Reddit changed how new
developers get them in late 2025:

- **developers.reddit.com is not where you get API keys for this app.** It is Reddit's Developer
  Platform ("Devvit"), for apps that run *inside* Reddit (custom posts, mod tools) on Reddit's
  servers. It does not give out a client id and secret for an outside server like this one.
- **Getting a client id and secret now needs Reddit's approval.** Under Reddit's Responsible
  Builder Policy, new Data API access is requested and approved by Reddit rather than created
  instantly. Start at https://www.reddit.com/prefs/apps. If it no longer lets you create an app,
  follow its link (or the Reddit Help Center's "Data API" articles) to the access request form.
  Describe the use honestly: a personal, non-commercial, self-hosted tool that runs read-only
  keyword searches every few minutes and stores nothing beyond post links and titles. Approval
  isn't guaranteed and can take a while.
- **Once approved**, create an app of type **script**. Any redirect URI works, e.g.
  `http://localhost:8080`, because this app only uses the app-only `client_credentials` flow. The
  client id is the short string under the app name, and the secret is labelled `secret`. Enter both
  in Settings > Reddit, save, and press **Test Reddit**.

If you already have an older Reddit app, its client id and secret should still work: paste them in.

### Bluesky

Bluesky needs your handle and an App Password (Bluesky Settings > Privacy and security >
App passwords). Only video posts are collected; text posts, photo posts and replies are skipped.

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

- **TikTok** search is frequently blocked without logged-in cookies; the source then shows red in
  the UI. Expect intermittent gaps even with them.
- **Reddit** without credentials depends on Reddit tolerating the public endpoint from your IP.
- **X** needs burner accounts with cookies; accounts get rate limited or suspended.
- amd64 only (Google Chrome has no arm64 Linux build).
- Single-user: one shared password, no per-user accounts.
