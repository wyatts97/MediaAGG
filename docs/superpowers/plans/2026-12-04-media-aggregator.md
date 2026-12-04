# Media Aggregator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-hosted Docker app that polls YouTube, Reddit, Bluesky, TikTok and X for keyword matches, shows them in a sidebar-plus-masonry web feed, and optionally archives matched videos with yt-dlp.

**Architecture:** Two containers share one SQLite database on a volume. `web` (FastAPI) serves the REST API, the built React SPA and archived media files. `worker` runs the polling scheduler, the source plugins and the archive downloader. They talk only through the DB: settings are rows, and the archive queue is `Item.archive_status = 'queued'`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.x, SQLite (WAL + FTS5), httpx, yt-dlp, twscrape, TikTokApi, Playwright (with real Google Chrome), atproto, asyncpraw; React 18 + Vite + TypeScript + Tailwind + react-masonry-css; pytest + respx; Vitest + Testing Library; Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-04-media-aggregator-design.md` (read it before any task).

## Global Constraints

- Sources are exactly `youtube`, `reddit`, `bluesky`, `tiktok`, `x`. Free methods only; no paid scraping APIs.
- Images are x86_64 only. The worker image must contain **real Google Chrome stable**, not Playwright's bundled Chromium.
- Default poll intervals (minutes): youtube 30, reddit 5, bluesky 5, tiktok 15, x 15. TikTok and X get ±20% jitter.
- YouTube quota is 10,000 units/day, and each `search.list` costs 100 units.
- Archive defaults: auto-download **off**. Per-source defaults: youtube on, tiktok on, x on, reddit off, bluesky off. Max quality 1080p. Cap 500 GB. When full: `stop` (alternative: `delete_oldest`). Folder `/archive/<source>/`.
- **Video only:** archive only items with `media_type == "video"`.
- Feed retention: 30 days for items that aren't archived. Archived items are kept while their file exists.
- Matching: case-insensitive, whole-word, bare words ANDed, `"exact phrase"`, `-excluded`, leading `#` ignored.
- Dedup on `(source, source_id)`.
- A new keyword's first cycle adds items with `from_backfill=True`, and those are never auto-archived.
- Removing a keyword soft-deletes it. Its items and archived files are untouched.
- Single user. One app password, initially from the `APP_PASSWORD` env var and changeable in Settings. Session cookie.
- X and TikTok credentials are burner accounts. The UI must say so next to those inputs: "Use a throwaway account — it may get banned."
- The frontend is dark-first.

## Review Focus

1. **A source returns an item with an empty title/caption, or missing fields.** Expect it to be skipped by matching without crashing the cycle (test in Task 4).
2. **A source has no credentials yet** (no YouTube key, no X accounts). Expect the health dot to show grey "needs setup", with no failure count climbing to red and no crash loop (test in Task 5).
3. **Keywords with punctuation or non-ASCII letters** (`C++`, `Pokémon`, `AT&T`). Expect whole-word matching to still work and the regex not to error (test in Task 2).
4. **A video is deleted or private by the time it's downloaded, or the archive folder is unwritable.** Expect the item to become `failed` with an error message and not be retried in a loop (test in Task 10).
5. **Web and worker write to SQLite at the same time.** Expect no `database is locked` errors, using WAL plus `busy_timeout=5000` (test in Task 1).

---

## File Structure

```
docker-compose.yml   .env.example   README.md   .gitignore
docker/web.Dockerfile            # builds frontend, runs uvicorn
docker/worker.Dockerfile         # python + google-chrome-stable + ffmpeg
backend/pyproject.toml
backend/app/
  config.py          # env: DATA_DIR, ARCHIVE_DIR, APP_PASSWORD, SECRET_KEY
  db.py              # engine (WAL, busy_timeout), session factory, init_db() incl. FTS5
  models.py          # ORM models (Task 1)
  matching.py        # rule parsing + match (Task 2)
  settings_store.py  # typed settings w/ defaults (Task 3)
  sources/base.py    # RawItem, Source protocol, errors (Task 4)
  sources/{youtube,reddit,bluesky,x,tiktok}.py
  sources/registry.py
  worker/ingest.py   # dedup, match, keyword links, cursors, queue archive (Task 4)
  worker/health.py   # health state + backoff (Task 5)
  worker/quota.py    # YouTube projection (Task 6)
  worker/scheduler.py# main loop (Task 9)
  worker/__main__.py
  archive/downloader.py  archive/storage.py   # (Task 10)
  retention.py       # (Task 10)
  api/{auth,items,keywords,settings,sources,media}.py   main.py   # (Task 11)
backend/tests/...    (mirrors app/)
frontend/  (Vite React TS)  src/{api.ts, App.tsx, components/*, pages/*}
```

---

### Task 1: Project scaffold, config, DB and models

**Files:**
- Create: `.gitignore`, `backend/pyproject.toml`, `backend/app/{__init__,config,db,models}.py`, `backend/tests/conftest.py`, `backend/tests/test_db.py`

**Interfaces:**
- Produces:
  - `config.Settings` (pydantic-settings): `data_dir: Path = /data`, `archive_dir: Path = /archive`, `app_password: str`, `secret_key: str`.
  - `db.make_engine(url: str) -> Engine`, `db.SessionLocal`, `db.init_db(engine) -> None`. `init_db` creates the tables, the `items_fts` FTS5 table (`title`, `author`, `source`, content=`items`) and insert/update/delete triggers.
  - `models.SOURCES = ("youtube","reddit","bluesky","tiktok","x")`.
  - `Keyword(id, text: str unique, created_at, deleted_at: datetime|None)`
  - `Item(id, source, source_id, url, title, author, published_at, found_at, media_type: "video"|"image"|"text", thumbnail_url, embed_url, width, height, duration_s, seen: bool=False, hidden: bool=False, from_backfill: bool=False, archive_status: "none"|"queued"|"downloading"|"done"|"failed"="none", archive_path, archive_error, archived_at)`, with a unique constraint on `(source, source_id)`.
  - `ItemKeyword(item_id, keyword_id)`, with a composite PK.
  - `KeywordCursor(source, keyword_id, since: datetime|None, first_cycle_done: bool=False)`, with a composite PK.
  - `SourceState(source PK, last_run_at, next_run_at, last_success_at, last_new_item_at, last_error, consecutive_failures: int=0, needs_setup: bool=False, using_fallback: bool=False)`.
  - `Setting(key PK, value_json: str)`.
  - `conftest.py` fixtures: `engine` (temp-file SQLite via `make_engine` + `init_db`) and `session`.

- [ ] **Step 1:** Run `git init` at the repo root, add `.gitignore` (`.superpowers/`, `node_modules/`, `__pycache__/`, `.env`, `data/`, `archive/`), and write `pyproject.toml` with the stack's deps plus `[dev]` pytest, pytest-asyncio and respx.
- [ ] **Step 2: Write failing tests** in `tests/test_db.py`:
  - `test_wal_and_busy_timeout`: `PRAGMA journal_mode` is `"wal"` and `PRAGMA busy_timeout` is `5000`.
  - `test_item_unique_source_id`: inserting two `Item(source="youtube", source_id="abc")` raises `IntegrityError`.
  - `test_fts_indexes_items`: insert an item titled `"Starship flight 12"`; `SELECT rowid FROM items_fts WHERE items_fts MATCH 'starship'` returns its id.
  - `test_concurrent_writers` (Review Focus 5): two threads each open their own session and commit 50 items; all 100 rows exist and no `OperationalError` is raised.
- [ ] **Step 3:** Run `cd backend && pytest tests/test_db.py -v`. Expected: FAIL (import errors).
- [ ] **Step 4:** Implement `config.py`, `db.py` (set the pragmas in a `connect` event listener) and `models.py` per Interfaces.
- [ ] **Step 5:** Run `pytest tests/test_db.py -v`. Expected: 4 passed.
- [ ] **Step 6:** Commit with `git commit -m "feat: scaffold backend, db and models"`.

### Task 2: Keyword matching

**Files:** Create `backend/app/matching.py`, `backend/tests/test_matching.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Rule(words: tuple[str,...], phrases: tuple[str,...], excluded: tuple[str,...])`
  - `parse_rule(text: str) -> Rule`
  - `matches(rule: Rule, text: str) -> bool`
  - `search_query(rule: Rule) -> str` (the string sent to platforms: words plus quoted phrases, no exclusions)

- [ ] **Step 1: Write failing tests** with `@pytest.mark.parametrize` over (rule, text, expected):
  - `("rocket launch", "Launch of the ROCKET today", True)`: AND, any order, any case.
  - `("rocket launch", "rocket only", False)`
  - `("cat", "category news", False)`: whole-word.
  - `('"rocket launch"', "rocket launch live", True)` and `('"rocket launch"', "launch rocket", False)`
  - `("starship -crash", "starship crash video", False)` and `("starship -crash", "starship flight", True)`
  - `("#starship", "watching starship now", True)` and `("starship", "#starship clip", True)`
  - Review Focus 3: `("C++", "learning C++ today", True)`, `("pokémon", "Pokémon Day", True)`, `("AT&T", "AT&T outage", True)`, `("C++", "C", False)`
  - `("starship", "", False)`
  - `test_search_query`: `search_query(parse_rule('a "b c" -d')) == 'a "b c"'`.
- [ ] **Step 2:** Run `pytest tests/test_matching.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. For whole-word matching, use `re.escape(term)` wrapped in `(?<![\w])` … `(?![\w])` with `re.IGNORECASE | re.UNICODE`; this handles `C++` and `AT&T`. Strip leading `#` from both the terms and the text tokens.
- [ ] **Step 4:** Run the tests. Expected: all pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: keyword rule matching"`.

### Task 3: Settings store

**Files:** Create `backend/app/settings_store.py`, `backend/tests/test_settings_store.py`

**Interfaces:**
- Produces:
  - `DEFAULTS: dict[str, Any]` with exactly these keys:
    - `poll_interval_min.{youtube,reddit,bluesky,tiktok,x}` = 30, 5, 5, 15, 15
    - `source_enabled.{src}` = True
    - `archive.enabled` = False
    - `archive.sources` = `{"youtube":True,"tiktok":True,"x":True,"reddit":False,"bluesky":False}`
    - `archive.max_height` = 1080
    - `archive.cap_gb` = 500
    - `archive.when_full` = `"stop"`
    - `feed.retention_days` = 30
    - `feed.hide_seen` = False
    - `youtube.api_key` = `""`
    - `reddit.client_id` / `reddit.client_secret` = `""`
    - `bluesky.handle` / `bluesky.app_password` = `""`
    - `tiktok.ms_token` = `""`
    - `auth.password_hash` = `""`
  - `get(session, key) -> Any` (falls back to `DEFAULTS`), `set(session, key, value) -> None` (validates the key exists in `DEFAULTS` and the type matches; `archive.when_full` must be in `{"stop","delete_oldest"}`), `all_public(session) -> dict` (every key except `auth.password_hash`; secrets masked as `"••••"` when non-empty).
  - `SECRET_KEYS = {"youtube.api_key","reddit.client_secret","bluesky.app_password","tiktok.ms_token"}`

- [ ] **Step 1: Write failing tests:**
  - `test_defaults`: `get(s,"archive.enabled") is False` and `get(s,"poll_interval_min.youtube") == 30`.
  - `test_set_roundtrip`
  - `test_unknown_key_rejected`: raises `KeyError`.
  - `test_bad_when_full_rejected`: raises `ValueError`.
  - `test_secrets_masked`: after `set(s,"youtube.api_key","xyz")`, `all_public(s)["youtube.api_key"] == "••••"` and `"auth.password_hash" not in all_public(s)`.
- [ ] **Step 2:** Run `pytest tests/test_settings_store.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement per Interfaces.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: settings store with defaults"`.

### Task 4: Source interface and ingest

**Files:** Create `backend/app/sources/{__init__,base}.py`, `backend/app/worker/{__init__,ingest}.py`, `backend/tests/test_ingest.py`

**Interfaces:**
- Consumes: Task 1 models; Task 2 `parse_rule`, `matches`; Task 3 `get`.
- Produces:
  - `@dataclass RawItem(source_id: str, url: str, title: str, author: str, published_at: datetime, media_type: str, thumbnail_url: str|None=None, embed_url: str|None=None, width: int|None=None, height: int|None=None, duration_s: int|None=None)`
  - `class SourceError(Exception)`; `class NeedsSetup(SourceError)` (credentials missing)
  - `class Source(Protocol)`: `name: str`; `using_fallback: bool`; `async def search(self, query: str, since: datetime|None) -> list[RawItem]`
  - `ingest(session, source: str, keyword: Keyword, raw: list[RawItem]) -> list[Item]` (returns only newly created items). It:
    1. matches each raw item locally with `matches(parse_rule(keyword.text), raw.title or "")` and drops non-matches;
    2. upserts on `(source, source_id)`, adding an `ItemKeyword` link for an existing item rather than duplicating it;
    3. marks new items `from_backfill = not cursor.first_cycle_done`;
    4. sets `archive_status="queued"` when `archive.enabled`, `archive.sources[source]`, `media_type=="video"` and not `from_backfill`;
    5. sets `cursor.first_cycle_done=True` and `cursor.since = max(published_at)` of what was seen (unchanged if none);
    6. updates `SourceState.last_new_item_at` when anything is new.
  - `active_keywords(session) -> list[Keyword]` (where `deleted_at is None`)

- [ ] **Step 1: Write failing tests** (use a helper `raw(id, title, media_type="video")`):
  - `test_non_matching_dropped`
  - `test_dedup_links_second_keyword`: the same `source_id` ingested under two keywords gives one `Item` and two `ItemKeyword` rows.
  - `test_first_cycle_is_backfill_and_not_archived`: with `archive.enabled=True`, the first ingest gives `from_backfill=True` and `archive_status=="none"`; a second ingest of a new id gives `from_backfill=False` and `"queued"`.
  - `test_image_not_queued`: `media_type="image"`, after the first cycle and with the archive on, stays `"none"`.
  - `test_source_toggle_respected`: reddit video with `archive.sources.reddit=False` stays `"none"`.
  - `test_cursor_since_advances`
  - `test_empty_title_skipped` (Review Focus 1): `raw("1", "")` and a raw item with `title=None` are both dropped, with no exception.
  - `test_deleted_keyword_excluded_from_active`
- [ ] **Step 2:** Run `pytest tests/test_ingest.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement per Interfaces.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: source interface and ingest"`.

### Task 5: Health and backoff

**Files:** Create `backend/app/worker/health.py`, `backend/tests/test_health.py`

**Interfaces:**
- Produces:
  - `record_success(session, source, now)`: resets failures, clears `last_error` and `needs_setup`, and sets `last_success_at`.
  - `record_failure(session, source, err: Exception, now)`: a `NeedsSetup` sets `needs_setup=True` **without** incrementing failures; anything else increments `consecutive_failures` and stores `str(err)[:500]`.
  - `status(state: SourceState, now) -> Literal["setup","red","yellow","green","off"]`, with these exact thresholds: `setup` if `needs_setup`; `red` if failures ≥ 3; `yellow` if failures in 1–2, or `using_fallback`, or (`last_new_item_at` older than 72h while `last_success_at` is within the last interval × 2); otherwise `green`. `off` is decided by the caller when the source is disabled.
  - `next_run(interval_min: int, failures: int, now, jitter: bool, rng=random) -> datetime`: the base is `interval`; when failures ≥ 3 it is `interval * 2**(failures-2)`, capped at 360 min; jitter is ±20%.

- [ ] **Step 1: Write failing tests:**
  - `test_three_failures_red`
  - `test_two_failures_yellow`
  - `test_fallback_yellow`
  - `test_needs_setup_never_red` (Review Focus 2): five `record_failure(NeedsSetup())` calls give status `"setup"` and `consecutive_failures == 0`.
  - `test_success_resets`
  - `test_backoff_capped`: `next_run(15, 20, now, False) - now == timedelta(minutes=360)`.
  - `test_jitter_bounds`: 100 samples of `next_run(15,0,now,True)` all fall within 12–18 min.
- [ ] **Step 2:** Run `pytest tests/test_health.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: source health and backoff"`.

### Task 6: YouTube source and quota projection

**Files:** Create `backend/app/sources/youtube.py`, `backend/app/worker/quota.py`, `backend/tests/sources/test_youtube.py`, `backend/tests/fixtures/youtube_search.json`, `backend/tests/fixtures/youtube_videos.json`, `backend/tests/test_quota.py`

**Interfaces:**
- Consumes: Task 4 `RawItem`, `NeedsSetup`, `SourceError`.
- Produces:
  - `YouTubeSource(api_key: str, client: httpx.AsyncClient)`. `search` calls `GET https://www.googleapis.com/youtube/v3/search` with `part=snippet, type=video, order=date, maxResults=25, q=query, publishedAfter=since (RFC3339)`, then a single `videos?part=contentDetails,snippet&id=...` call to get durations (ISO-8601 → seconds). It also detects Shorts (duration ≤ 60 s → height > width) so the masonry card is tall. `embed_url=https://www.youtube.com/embed/{id}` and `media_type="video"`. An empty key raises `NeedsSetup`; HTTP 403 `quotaExceeded` raises `SourceError("quota exceeded")`.
  - `quota.projected_units(n_keywords: int, interval_min: int) -> int` = `n_keywords * ceil(1440/interval_min) * 101` (100 for search plus 1 for the videos call).
  - `quota.DAILY_LIMIT = 10_000`

- [ ] **Step 1:** Record trimmed real responses into the two fixture files (3 videos, one with `PT45S`).
- [ ] **Step 2: Write failing tests** (respx mocks):
  - `test_maps_fields`: 3 `RawItem`s with the correct `url`, `duration_s`, and the Short marked tall.
  - `test_empty_key_needs_setup`
  - `test_quota_error`
  - `test_projected_units`: `projected_units(2, 30) == 2*48*101`.
- [ ] **Step 3:** Run `pytest tests/sources/test_youtube.py tests/test_quota.py -v`. Expected: FAIL.
- [ ] **Step 4:** Implement.
- [ ] **Step 5:** Run the tests. Expected: pass.
- [ ] **Step 6:** Commit with `git commit -m "feat: youtube source and quota projection"`.

### Task 7: Reddit and Bluesky sources

**Files:** Create `backend/app/sources/{reddit,bluesky}.py`, tests and fixtures under `backend/tests/sources/`

**Interfaces:**
- Produces:
  - `RedditSource(client_id: str, client_secret: str, http: httpx.AsyncClient)`. With credentials it uses the OAuth app-only token and `https://oauth.reddit.com/search`; without them it uses public `https://www.reddit.com/search.json`. Both send `q, sort=new, t=day, limit=50, type=link` and a descriptive generic User-Agent (`media-aggregator/0.1`). `media_type`: `"video"` if `is_video` or the domain is in `{v.redd.it, youtube.com, youtu.be}`; `"image"` if `post_hint=="image"` or `is_gallery`; else `"text"`. `url=https://www.reddit.com{permalink}`. Credentials are optional, so it never raises `NeedsSetup`.
  - `BlueskySource(handle: str, app_password: str)`. Uses `atproto.AsyncClient`, logging in when credentials are set, and `app.bsky.feed.search_posts(q=query, sort="latest", since=since, limit=50)`. Title = record text. `media_type` comes from the embed type: `app.bsky.embed.video` → video, `images` → image, otherwise text. URL: `https://bsky.app/profile/{handle}/post/{rkey}`. If unauthenticated search is refused (401/403), it raises `NeedsSetup`.

- [ ] **Step 1: Write failing tests** with recorded fixtures:
  - `test_reddit_media_types` (one each of video, image, gallery, text)
  - `test_reddit_public_when_no_creds` (asserts the `www.reddit.com/search.json` route is hit)
  - `test_bluesky_maps_video_embed`
  - `test_bluesky_unauth_refused_needs_setup`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement both.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: reddit and bluesky sources"`.

### Task 8: X and TikTok sources

**Files:** Create `backend/app/sources/{x,tiktok}.py`, `backend/app/sources/registry.py`, tests under `backend/tests/sources/`

**Interfaces:**
- Consumes: `twscrape.API(pool_path)`, `TikTokApi`, `playwright.async_api`.
- Produces:
  - `XSource(pool_path: Path)`. Uses `twscrape.API(str(pool_path))`. If the account pool has no active accounts, it raises `NeedsSetup`. It runs `api.search(f"{query} since:{YYYY-MM-DD}", limit=50, kv={"product":"Latest"})`. `media_type`: video if any `media.videos`, image if any `media.photos`, else text. URL `https://x.com/{user}/status/{id}`. Pin twscrape `>=0.21.1`.
  - `x_accounts.add(pool_path, username, cookies: str) -> None`, `list() -> list[dict(username, active, last_used)]`, `remove(username)`, all wrapping twscrape's `AccountsPool`.
  - `TikTokSource(ms_token: str, chrome_channel: str = "chrome")`. The primary method is `_search_browser(query)`: Playwright `chromium.launch(channel="chrome", headless=True)`, then go to `https://www.tiktok.com/search/video?q={query}`, collect JSON from responses whose URL contains `/api/search/item/full/` (or `/api/search/general/full/`), and map each `item` (`id`, `desc` → title, `author.uniqueId`, `createTime`, `video.cover`, `video.width/height/duration`) to `RawItem(media_type="video", url=https://www.tiktok.com/@{author}/video/{id}, embed_url=https://www.tiktok.com/embed/v2/{id})`. On an exception, or zero items on 2 consecutive cycles while previous cycles had results, it falls back to `_search_tiktokapi(query)` (a hashtag feed via `TikTokApi.hashtag(name=query.lstrip('#'))`, only for a single-token query; otherwise it re-raises) and sets `self.using_fallback=True`. A single-`#tag` query goes straight to the fallback. A successful primary search sets `using_fallback=False`. Items older than `since` are filtered out.
  - `registry.build_sources(session, data_dir: Path, http) -> dict[str, Source]`, which reads credentials from the settings store.

- [ ] **Step 1: Write failing tests**, monkeypatching the browser and TikTokApi calls with recorded JSON:
  - `test_x_no_accounts_needs_setup`
  - `test_x_maps_media` (a stubbed `api.search` async-generator yields 3 tweets)
  - `test_tiktok_browser_maps_items` (stub `_search_browser` network capture with a fixture)
  - `test_tiktok_fallback_on_error_sets_flag`
  - `test_tiktok_hashtag_goes_to_fallback`
  - `test_tiktok_multiword_error_reraises_when_fallback_inapplicable`
  - `test_tiktok_filters_since`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5: Manual live check** (not in CI): `python -m app.sources.tiktok "rocket launch"` prints ≥1 item when run on a machine with Chrome. Record the result in the commit message.
- [ ] **Step 6:** Commit with `git commit -m "feat: x and tiktok sources"`.

### Task 9: Worker scheduler

**Files:** Create `backend/app/worker/{scheduler,__main__}.py`, `backend/tests/test_scheduler.py`

**Interfaces:**
- Consumes: Tasks 3–8.
- Produces:
  - `async run_cycle(session_factory, sources: dict[str, Source], now) -> None`. For each enabled source whose `SourceState.next_run_at <= now` (or is null), it runs `search(search_query(rule), cursor.since)` for each active keyword, one after another, then `ingest`. It records success, or failure on the first exception (stopping that source's cycle). It then sets `next_run_at = health.next_run(...)` with `jitter = source in {"tiktok","x"}` and stores `using_fallback` from the source. One source's exception never stops other sources.
  - `async main()`: rebuilds sources via `build_sources` each loop (so new credentials apply), then calls `run_cycle`, `archive.downloader.process_queue` (Task 10), and once an hour `retention.purge` (Task 10), sleeping 15 s between loops.

- [ ] **Step 1: Write failing tests** with fake `Source` classes:
  - `test_one_source_failure_isolated`: youtube raises and reddit still ingests; youtube failures == 1.
  - `test_not_due_skipped`
  - `test_disabled_skipped`
  - `test_keywords_searched_sequentially_with_cursor_since`
  - `test_fallback_flag_persisted`
- [ ] **Step 2:** Run `pytest tests/test_scheduler.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: worker scheduler"`.

### Task 10: Archive downloader, storage cap and retention

**Files:** Create `backend/app/archive/{__init__,downloader,storage}.py`, `backend/app/retention.py`, `backend/tests/test_archive.py`, `backend/tests/test_retention.py`

**Interfaces:**
- Produces:
  - `storage.used_bytes(archive_dir: Path) -> int`
  - `storage.make_room(session, archive_dir, cap_bytes, needed_bytes=0) -> bool`: returns True if under the cap. With `when_full=="delete_oldest"` it deletes the oldest `archived_at` files, sets those items to `archive_status="none"` and `archive_path=None`, and returns True once under the cap. With `"stop"` it returns False.
  - `downloader.download(item: Item, archive_dir: Path, max_height: int) -> Path`: yt-dlp `YoutubeDL` with `format=f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"`, `merge_output_format="mp4"`, `outtmpl=str(archive_dir/item.source/"%(upload_date)s - %(title).80B [%(id)s].%(ext)s")`, `noplaylist=True`, and cookies from `/data/cookies/{source}.txt` when present.
  - `downloader.process_queue(session_factory, archive_dir, *, download=download) -> None`: takes up to 2 `queued` items, oldest first. It calls `make_room`, and if that returns False it leaves the items queued and stops. Otherwise it sets `downloading`, then `done` + `archive_path` + `archived_at`, or `failed` + `archive_error` on **any** exception. Failed items are never re-queued automatically; only "Archive now" re-queues them. On startup, items stuck in `downloading` are reset to `queued`.
  - `retention.purge(session, now) -> int`: deletes items with `found_at < now - retention_days` and `archive_status != "done"`. It also deletes `done` items whose file no longer exists. Returns the count.

- [ ] **Step 1: Write failing tests** (inject a fake `download`):
  - `test_success_sets_done`
  - `test_download_error_sets_failed_not_retried` (Review Focus 4): a fake that raises `yt_dlp.utils.DownloadError("Private video")` gives `failed`, `"Private video" in archive_error`, and a second `process_queue` call does not invoke the fake again.
  - `test_unwritable_dir_fails_cleanly` (Review Focus 4): a fake that raises `PermissionError` gives `failed`.
  - `test_cap_stop_leaves_queued`
  - `test_cap_delete_oldest_frees_space`
  - `test_stuck_downloading_reset`
  - `test_retention_keeps_archived`
  - `test_retention_drops_done_with_missing_file`
- [ ] **Step 2:** Run `pytest tests/test_archive.py tests/test_retention.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: archive downloader, storage cap, retention"`.

### Task 11: Web API

**Files:** Create `backend/app/main.py`, `backend/app/api/{__init__,auth,items,keywords,settings,sources,media}.py`, `backend/tests/api/test_*.py`

**Interfaces:**
- Consumes: Tasks 1–5, 6 (`quota`), 8 (`x_accounts`), 10.
- Produces these routes (all under `/api`, all requiring the session cookie except `POST /api/login`):
  - `POST /login {password}` → 204 plus a signed cookie (itsdangerous, `SECRET_KEY`). The password is checked against `auth.password_hash` (argon2) or, if that's empty, against `APP_PASSWORD`. `POST /logout`. `PUT /password {current, new}`.
  - `GET /items?source=&keyword_id=&q=&unseen=&cursor=&limit=40` → `{items: ItemOut[], next_cursor}`. Newest `found_at` first, hidden items excluded, `q` searched via `items_fts`. `ItemOut` = the Item fields plus `keywords: [{id,text}]` and `media_url` (`/media/{id}` when done, else null).
  - `POST /items/{id}/seen`, `POST /items/{id}/hide`, `POST /items/{id}/archive` (sets `queued` even when auto-archive is off or the item previously `failed`; returns 409 for non-video).
  - `GET /keywords`, `POST /keywords {text}` (validates with `parse_rule`; 400 if it has no words or phrases), `DELETE /keywords/{id}` (soft delete).
  - `GET /settings` → `all_public`; `PATCH /settings {key: value,...}` (a masked `"••••"` value is ignored).
  - `GET /sources` → per source: `{name, enabled, status, last_success_at, last_error, unread_count, interval_min}`, plus `youtube_quota: {projected, limit}`.
  - `GET /x/accounts`, `POST /x/accounts {username, cookies}`, `DELETE /x/accounts/{username}`.
  - `GET /media/{item_id}`: `FileResponse` with range support for `done` items, only from paths inside `ARCHIVE_DIR` (403 otherwise).
  - `main.app` serves `frontend/dist` at `/` with an SPA fallback to `index.html`.

- [ ] **Step 1: Write failing tests** with FastAPI `TestClient`:
  - `test_requires_login` (401)
  - `test_login_with_env_password`
  - `test_items_filter_by_source_and_keyword`
  - `test_items_fts_search`
  - `test_items_pagination_cursor`
  - `test_archive_now_on_failed_requeues`
  - `test_archive_now_image_409`
  - `test_keyword_soft_delete_keeps_items`
  - `test_settings_masked_value_ignored_on_patch`
  - `test_sources_status_and_quota`
  - `test_media_path_traversal_403` (an item with `archive_path="/etc/passwd"` returns 403)
- [ ] **Step 2:** Run `pytest tests/api -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: web api"`.

### Task 12: Frontend — login, shell and feed (layout C)

**Files:** Create `frontend/` (Vite React TS + Tailwind), `src/api.ts`, `src/App.tsx`, `src/components/{Sidebar,TopBar,ItemCard,Player,Masonry}.tsx`, `src/pages/{Login,Feed}.tsx`, `src/**/*.test.tsx`

**Interfaces:**
- Consumes: Task 11 routes. `api.ts` exports typed wrappers: `login, listItems, markSeen, hideItem, archiveItem, listKeywords, addKeyword, deleteKeyword, getSources, getSettings, patchSettings, listXAccounts, addXAccount, removeXAccount`.
- Produces (layout C per spec §9 and `mockups/feed-layouts.html`):
  - **Sidebar:** "All" plus five sources, each with a health dot (green/yellow/red/grey "setup"/hollow "off") and an unread count; a keyword list with click-to-filter and `+ add keyword`. On narrow screens it collapses to a hamburger menu.
  - **TopBar:** search box (debounced 300 ms → `q`) and a Settings link.
  - **Masonry:** 1/2/3/4 columns at the sm/md/lg/xl breakpoints. Each card's media box uses `aspect-ratio: width/height` (default 16/9; TikTok 9/16 when unknown). Text and image posts render as text and image cards.
  - **ItemCard:** source badge, relative time, matched keyword words highlighted in the title, ARCHIVED badge, and actions Play / Archive now (video only) / Hide / Open original. Marks the item seen when it is 50% visible (IntersectionObserver).
  - **Player:** a modal that uses `<video src=media_url>` when archived, else an iframe to `embed_url`, else opens the original URL.
  - Infinite scroll via `next_cursor`, and `getSources` refreshed every 30 s.
  - When the `feed.hide_seen` setting is true, the feed passes `unseen=1` to `listItems`.

- [ ] **Step 1: Write failing Vitest tests:**
  - `Sidebar renders status dots per source` (yellow for `"yellow"`, grey for `"setup"`)
  - `ItemCard highlights matched words`
  - `ItemCard hides Archive now for non-video`
  - `ItemCard uses aspect ratio from width/height`
  - `Player prefers local media_url over embed`
- [ ] **Step 2:** Run `cd frontend && npx vitest run`. Expected: FAIL.
- [ ] **Step 3:** Implement. It is dark-first, using the mockup palette (`#0f1115` background, `#7c9cff` accent, the source colours from the mockup).
- [ ] **Step 4:** Run `npx vitest run && npm run build`. Expected: tests pass and `dist/` is built.
- [ ] **Step 5:** Commit with `git commit -m "feat: feed ui (sidebar + masonry)"`.

### Task 13: Frontend — Settings page

**Files:** Create `frontend/src/pages/Settings.tsx`, `frontend/src/pages/Settings.test.tsx`

**Interfaces:**
- Consumes: Task 12 `api.ts`.
- Produces these sections, matching the spec's settings sketch:
  - **Keywords:** add/delete, with a help line on the rule syntax.
  - **Sources:** per source, an on/off switch, an interval input, credential inputs (secrets shown as `••••` and only sent when changed), and health details (`last_success_at`, `last_error`). YouTube shows the projected quota as "N / 10,000 units per day", in red when over. X has an account list with an add form (username + cookies textarea) and the burner warning. TikTok has the optional `ms_token` field and the burner warning.
  - **Archive:** auto-download toggle, per-source checkboxes, max quality select (`480/720/1080/1440/2160`), cap in GB, a when-full radio, and the folder shown read-only (`/archive`).
  - **Feed:** retention days and hide seen.
  - **Security:** change password.

- [ ] **Step 1: Write failing tests:**
  - `shows quota warning when projected > limit`
  - `does not send masked secret unchanged`
  - `burner warning visible for X and TikTok`
  - `archive toggles patch archive.sources`
- [ ] **Step 2:** Run `npx vitest run`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `npx vitest run`. Expected: pass.
- [ ] **Step 5:** Commit with `git commit -m "feat: settings page"`.

### Task 14: Docker packaging and end-to-end smoke test

**Files:** Create `docker/web.Dockerfile`, `docker/worker.Dockerfile`, `docker-compose.yml`, `.env.example`, `README.md`, `scripts/smoke.sh`

**Interfaces:**
- Produces:
  - `web.Dockerfile`: a multi-stage build that compiles `frontend/` with node:20 and then runs `python:3.12-slim` + backend + `dist/` with `uvicorn app.main:app --host 0.0.0.0 --port 8080`.
  - `worker.Dockerfile`: `python:3.12-slim` + `ffmpeg` + **`google-chrome-stable`** (from Google's apt repo, x86_64) + `playwright` (the Python package only; no `playwright install chromium`). Command: `python -m app.worker`.
  - `docker-compose.yml`: services `web` (port `8080:8080`) and `worker`, both with `./data:/data` and `${ARCHIVE_PATH:-./archive}:/archive`, `restart: unless-stopped`, env from `.env`, and `platform: linux/amd64`.
  - `.env.example`: `APP_PASSWORD`, `SECRET_KEY`, `ARCHIVE_PATH`.
  - `README.md`: setup steps; how to get a YouTube API key; how to export X/TikTok cookies from a **throwaway** account; and how to update scrapers (`docker compose build --pull worker`).

- [ ] **Step 1:** Write `scripts/smoke.sh`. It runs `docker compose up -d --build`, waits for `GET /api/sources` to return 401 (meaning the server is up), logs in with `APP_PASSWORD`, posts the keyword `test`, sets `reddit` to a 1-minute interval, waits up to 3 min for `GET /api/items?source=reddit` to return ≥1 item, and finally checks that `docker compose exec worker google-chrome --version` prints `Google Chrome`.
- [ ] **Step 2:** Run `bash scripts/smoke.sh`. Expected: FAIL (nothing built yet).
- [ ] **Step 3:** Write the Dockerfiles, compose file, `.env.example` and README.
- [ ] **Step 4:** Run `bash scripts/smoke.sh`. Expected: it exits 0 and prints the Chrome version.
- [ ] **Step 5:** Run the full backend suite with `cd backend && pytest -q`. Expected: all pass.
- [ ] **Step 6:** Commit with `git commit -m "feat: docker packaging and smoke test"`.
