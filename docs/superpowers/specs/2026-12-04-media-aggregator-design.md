# Self-Hosted Keyword Media Aggregator — Design

Date: 2026-12-04 · Status: draft for approval · Working name: "Media Aggregator" (final name is the builder's call)

## 1. Intent

A personal app that runs 24/7 on the owner's home server in Docker. The owner enters keywords. The app keeps checking YouTube, Reddit, Bluesky, TikTok and X, and collects any new post or video whose title (or post text) matches into one web feed. Optionally, it automatically downloads and archives the matching media to the server's disk.

The point is to watch a topic across platforms from one place, without opening five apps and searching each one by hand, and to keep copies of media that might disappear.

## 2. Goals

- Keyword search across **YouTube, Reddit, Bluesky, TikTok, X/Twitter**, polled automatically on a schedule.
- A web UI with **one feed per source plus an "All" feed** merging everything newest-first.
- **Archive options in Settings**: auto-download matched media when enabled, with per-source toggles.
- A **source health** indicator, so the owner can see when a fragile source (TikTok, X) has broken.
- Deployable with a single `docker compose up`.

## 3. Non-goals (v1)

- Notifications (push, email, Discord, etc.).
- Multiple users or accounts. The app is single-user, behind one app password.
- Instagram or other sources.
- Filtering by channel/author, or hashtag-only rules. Matching is text-only.
- Paid scraping APIs. **Free methods only** (owner's decision).
- Recommendations, ranking or algorithmic sorting. The feed is chronological.

## 4. Anti-goals (failure even if it "works")

- **One broken source takes down the app or the other sources.** Each source must fail in isolation.
- **The archive silently fills the disk.** A storage cap and a defined behavior when it's full are required.
- **The owner's real social accounts get banned.** X (and TikTok, if logged in) use burner accounts or cookies supplied by the owner. Docs and UI must say so.
- **The feed fills with duplicates.** An item appears once, even if several keywords match it.
- **Breakage is invisible.** A source that has stopped returning results must show as unhealthy, not just look quiet.

## 5. Constraints

- Runs in Docker on a home server, always on. The owner's server is **x86_64 (Intel/AMD)**. Build x86_64 images only; arm64 is out of scope for v1, because real Chrome for TikTok has no Linux arm64 build.
- Free source access only:
  - **YouTube Data API v3**: free key, about 10,000 quota units/day. A `search.list` call costs 100 units, so roughly 100 searches/day **in total across all keywords**. The polling schedule must respect this; see §8.
  - **X and TikTok** have no free official search. They rely on community scrapers that break periodically and need updating.
- TikTok returns empty search results to Playwright's bundled Chromium. Real Chrome (or Chrome-for-Testing with the stable channel) is reported to work. Guest search returns only about 6–20 results per keyword per request. That's acceptable because we poll often and want only new items.

## 6. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Python backend (FastAPI + worker) + React SPA | Every hard dependency (yt-dlp, twscrape, TikTokApi, atproto) is best maintained in Python. Two languages total. |
| B | All TypeScript (Next.js/SvelteKit + BullMQ/Redis) | One language, but yt-dlp becomes a subprocess and the X/TikTok scraping tools for Node are thinner and break more. |
| C | Glue existing tools (RSSHub + Miniflux + yt-dlp cron) | Fastest to stand up, but the UI is a feed reader (no tabbed media feeds) and archiving is bolted on. |

**The owner picked A.** RSSHub stays as a possible future fallback source adapter, not part of v1.

## 7. Architecture (decided)

```
docker-compose
├── web     FastAPI: REST API + serves the built React SPA + serves archived media files
├── worker  Python: scheduler + source plugins + archive downloader (yt-dlp)
│           image includes Chrome (for TikTok Playwright search)
└── volumes  /data (SQLite DB, twscrape account DB, cookies)   /archive (downloaded media)
```

- **Database:** SQLite (WAL mode) on the `/data` volume, shared by web and worker. Postgres is an optional later swap; keep the data layer ORM-based (SQLAlchemy) so this stays cheap.
- **Worker ↔ web:** they communicate only through the DB. Settings changes are rows the worker re-reads each cycle; "Archive now" is a queued job row. No Redis in v1.
- **Frontend:** React + Vite + Tailwind, built into static files served by FastAPI. Live updates via polling or SSE (builder's call).
- **Auth:** one app password (set via env var on first run, changeable in Settings). Session cookie.

### Source plugins

Every source implements one interface, roughly `search(keyword, since) -> list[Item]`, plus health reporting. A plugin failure is caught, recorded and backed off; it never crashes the worker.

| Source | Library / method | Credentials | Default interval |
|---|---|---|---|
| YouTube | YouTube Data API v3 `search.list` (`order=date`, `publishedAfter`) | API key (required) | 30 min |
| Reddit | Reddit search API (asyncpraw, or the public JSON endpoint) | Optional Reddit app creds | 5 min |
| Bluesky | `atproto` SDK `app.bsky.feed.searchPosts` (`sort=latest`) | App password (optional if search works without one) | 5 min |
| TikTok | Primary: Playwright with **real Chrome**, running the site search and reading the intercepted search API responses (the method `tokscrape` uses). Secondary: `TikTokApi` (davidteather) hashtag feed, used when a keyword is a single word or `#tag`. | Optional cookies / `ms_token` | 15 min ± jitter |
| X / Twitter | `twscrape` (vladkens), Latest search | One or more **burner** accounts (cookies), added in Settings | 15 min ± jitter |

*(Design call)* For TikTok, `TikTokApi` is a **fallback only**: it is used when the Playwright search fails for a cycle, or when the keyword is a single `#tag`. It is not run alongside the primary search, so traffic stays low. While it is running on the fallback, TikTok's health dot shows **yellow**.

Library picks are based on current maintenance (twscrape had releases in Nov/Dec 2026; TikTokApi was updated Nov 2026). Pin versions, and make updating them easy (one `pip` bump + image rebuild).

## 8. Behavior (decided)

### Keywords and matching
- Global keyword list, shared by all sources.
- Case-insensitive matching against the title, or the post text/caption when there is no title (TikTok, X, Bluesky, text-only Reddit posts).
- Rule syntax: `"exact phrase"` and `-excluded` words. Matching is re-checked locally after the platform search, because platform search is fuzzy.
- *(Design call)* Bare words are **AND**ed: `rocket launch` means both words appear, in any order. Matching is **whole-word**, so `cat` does not match `category`. A leading `#` is ignored when matching, so `#starship` matches the word "starship".
- Dedup key: `(source, source_post_id)`. An item matched by several keywords is stored once and lists every keyword it matched.
- *(Design call)* **New keywords / first run:** the first cycle takes one page of each source's newest results. Those items go into the feed but are **never auto-archived**; only items found after that first cycle are. After that, `since` is tracked per (source, keyword).
- *(Design call)* **Removing a keyword:** its items stay in the feed until normal retention removes them. Archived files are **never** deleted because a keyword was removed; only the storage-cap rule or the owner deletes them. Keywords are soft-deleted so the item-to-keyword links survive.

### Polling
- Each source has its own interval (defaults in the table above), editable in Settings, with random jitter for TikTok and X.
- Keywords are searched one after another within a source cycle. YouTube's interval must keep `keywords × polls/day × 100 units` under the daily quota. The UI shows the projected quota use and warns when it would exceed it.
- **Health:** each source tracks its last success, last error and consecutive failures. Green = last cycle OK. Yellow = recent failures or zero results for an unusually long time. Red = N consecutive failures (with exponential backoff). Shown as dots in the sidebar and with details in Settings.

### Archive
- Global **Auto-download** toggle, off by default, plus per-source toggles (default: YouTube, TikTok, X on; Reddit, Bluesky off).
- Downloading uses yt-dlp as a library, with a max-quality setting (default 1080p) and a filename template (builder's call), saved under `/archive/<source>/…`.
- **Video only** (owner's decision). Only items with video are archived. Text-only posts and image or gallery posts are never archived; image posts still show their pictures in the feed, loaded from the source site. No image downloader in v1.
- **Storage cap** (default 500 GB) with a "when full" setting: *stop downloading* (default) or *delete oldest archived*.
- **"Archive now"** on any card queues a download even when auto-download is off.
- Archived items show an "ARCHIVED" badge and play from the local file.

### Feed retention
- Items that aren't archived are kept 30 days (configurable). Archived items are kept as long as their file exists.
- Seen/unread state per item; an optional "hide seen" filter.

## 9. UI (decided: layout C, sidebar + masonry)

A mockup is in `mockups/feed-layouts.html` (option C).

- **Top bar:** app name, a search box, Settings. *(Design call)* The search box searches **every stored feed item** (title/text, author, source), archived or not, using SQLite FTS5. Items that have expired under retention are no longer searchable.
- **Left sidebar:** "All" plus one entry per source, each with a health dot and unread count. Below that, the keyword list (click to filter, `+ add keyword`). On mobile it collapses into a menu.
- **Main area:** masonry cards that keep each item's real aspect ratio (vertical TikToks aren't cropped). Text-only posts appear as text cards. Each card shows a source badge, relative time, matched keyword(s) highlighted in the title, and an ARCHIVED badge when one applies.
- **Card actions:** play inline (local file if archived, otherwise the platform's embed where allowed, otherwise a link out), **Archive now**, **Hide**, **Open original**.
- **Settings sections:** Keywords · Sources (on/off, interval, credentials, health details) · Archive (toggle, per-source, quality, folder, cap, when-full) · Feed (retention, hide seen) · Security (app password).

## 10. Left to the builder

- The final app name, visual styling and theme (the mockup is dark; keep it dark-first).
- Exact DB schema, API routes, and whether live updates use polling or SSE.
- Scheduler mechanism inside the worker (APScheduler, a plain asyncio loop, etc.).
- The yt-dlp filename template and folder structure under `/archive/<source>/`.
- Thresholds for the yellow/red health states.
- Whether Reddit uses asyncpraw or the public JSON endpoint.
- How TikTok's Chrome is installed in the worker image, as long as it's real Chrome rather than bundled Chromium.
- Test strategy. At minimum, unit-test the matching rules and dedup, and have each source plugin run against recorded responses.
