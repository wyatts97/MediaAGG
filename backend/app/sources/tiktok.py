import asyncio
import os
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import quote

from app.sources.base import RawItem, SourceError

SEARCH_URL = "https://www.tiktok.com/search/video?q={q}"
CAPTURE_PATHS = ("/api/search/item/full/", "/api/search/general/full/")
FALLBACK_AFTER_EMPTY = 2
HASHTAG_COUNT = 30
BLOCKED_MSG = "tiktok search API not reached (likely blocked)"


def _env_headless() -> bool:
    return os.environ.get("TIKTOK_HEADLESS", "1") != "0"


def _default_playwright() -> Any:
    from playwright.async_api import async_playwright

    return async_playwright()


def extract_items(payload: Any) -> list[dict]:
    """Pull video item dicts out of a captured TikTok search response."""
    if not isinstance(payload, dict):
        return []
    items = [i for i in payload.get("item_list") or [] if isinstance(i, dict)]
    for entry in payload.get("data") or []:  # general/full shape
        item = entry.get("item") if isinstance(entry, dict) else None
        if isinstance(item, dict):
            items.append(item)
    return items


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def map_item(item: dict) -> RawItem | None:
    vid = str(item.get("id") or "")
    author = (item.get("author") or {}).get("uniqueId") if isinstance(
        item.get("author"), dict) else None
    created = _int(item.get("createTime"))
    if not vid or not author or created is None:
        return None
    video = item.get("video") if isinstance(item.get("video"), dict) else {}
    return RawItem(
        source_id=vid,
        url=f"https://www.tiktok.com/@{author}/video/{vid}",
        title=item.get("desc") or "",
        author=author,
        published_at=datetime.fromtimestamp(created, tz=timezone.utc),
        media_type="video",
        thumbnail_url=video.get("cover") or None,
        embed_url=f"https://www.tiktok.com/embed/v2/{vid}",
        width=_int(video.get("width")),
        height=_int(video.get("height")),
        duration_s=_int(video.get("duration")),
    )


class TikTokSource:
    name = "tiktok"

    def __init__(
        self,
        ms_token: str,
        chrome_channel: str = "chrome",
        headless: bool | None = None,
        playwright_factory: Callable[[], Any] = _default_playwright,
    ):
        self.ms_token = ms_token
        self.chrome_channel = chrome_channel
        # TIKTOK_HEADLESS=0 runs headed (e.g. under Xvfb in the worker container)
        self.headless = _env_headless() if headless is None else headless
        self._playwright = playwright_factory
        self.using_fallback = False
        # per-query fallback bookkeeping
        self._had_results: set[str] = set()
        self._empty_streak: dict[str, int] = {}

    async def _search_browser(self, query: str) -> list[dict]:
        """Load the search page in real Chrome and capture the search API JSON.

        Raises SourceError if no search API response was intercepted (blocked);
        an intercepted response with no items is a genuine zero.
        """
        payloads: list[Any] = []
        pending: list[asyncio.Task] = []

        def wanted(resp: Any) -> bool:
            return any(p in resp.url for p in CAPTURE_PATHS)

        async def grab(resp: Any) -> None:
            try:
                payloads.append(await resp.json())
            except Exception:
                pass

        def on_response(resp: Any) -> None:
            if wanted(resp):
                pending.append(asyncio.ensure_future(grab(resp)))

        async with self._playwright() as pw:
            browser = await pw.chromium.launch(
                channel=self.chrome_channel, headless=self.headless)
            try:
                context = await browser.new_context()
                if self.ms_token:
                    await context.add_cookies([{
                        "name": "msToken", "value": self.ms_token,
                        "domain": ".tiktok.com", "path": "/",
                    }])
                page = await context.new_page()
                page.on("response", on_response)
                await page.goto(SEARCH_URL.format(q=quote(query)),
                                wait_until="domcontentloaded", timeout=30000)
                try:
                    await page.wait_for_event("response", predicate=wanted, timeout=15000)
                except Exception:
                    pass  # checked below: no payload means blocked
                await page.wait_for_timeout(1500)
                await asyncio.gather(*pending, return_exceptions=True)
            finally:
                await browser.close()

        if not payloads:
            raise SourceError(BLOCKED_MSG)
        seen: set[str] = set()
        items = []
        for payload in payloads:
            for item in extract_items(payload):
                key = str(item.get("id"))
                if key not in seen:
                    seen.add(key)
                    items.append(item)
        return items

    async def _search_tiktokapi(self, tag: str) -> list[dict]:
        """Hashtag feed via TikTokApi (its own Playwright session, closed after)."""
        from TikTokApi import TikTokApi

        async def chrome_context(pw: Any) -> Any:
            browser = await pw.chromium.launch(
                channel=self.chrome_channel, headless=self.headless)
            return await browser.new_context()

        async with TikTokApi() as api:
            await api.create_sessions(
                num_sessions=1,
                ms_tokens=[self.ms_token] if self.ms_token else None,
                browser_context_factory=chrome_context,
            )
            return [v.as_dict async for v in api.hashtag(name=tag).videos(count=HASHTAG_COUNT)]

    async def _fallback(self, query: str, cause: Exception | None) -> list[dict]:
        tokens = query.split()
        if len(tokens) != 1:
            if isinstance(cause, SourceError):
                raise cause
            if cause is not None:
                raise SourceError(f"tiktok search failed: {type(cause).__name__}") from cause
            return []
        try:
            raw = await self._search_tiktokapi(tokens[0].lstrip("#"))
        except Exception as e:
            raise SourceError(f"tiktok fallback failed: {type(e).__name__}") from e
        self.using_fallback = True
        return raw

    async def _raw_search(self, query: str) -> list[dict]:
        if query.strip().startswith("#") and len(query.split()) == 1:
            return await self._fallback(query, None)
        try:
            raw = await self._search_browser(query)
        except Exception as e:
            return await self._fallback(query, e)
        if raw:
            self._had_results.add(query)
            self._empty_streak[query] = 0
            self.using_fallback = False
            return raw
        streak = self._empty_streak.get(query, 0) + 1
        self._empty_streak[query] = streak
        if query in self._had_results and streak >= FALLBACK_AFTER_EMPTY:
            return await self._fallback(query, None)
        self.using_fallback = False
        return raw

    async def search(self, query: str, since: datetime | None) -> list[RawItem]:
        raw = await self._raw_search(query)
        since_utc = since.astimezone(timezone.utc) if since is not None else None
        items = []
        for entry in raw:
            item = map_item(entry)
            if item is None:
                continue
            if since_utc is not None and item.published_at < since_utc:
                continue
            items.append(item)
        return items


if __name__ == "__main__":
    import sys

    async def _main(query: str) -> None:
        src = TikTokSource(ms_token="")
        items = await src.search(query, None)
        print(f"{len(items)} items (using_fallback={src.using_fallback})")
        for i in items:
            print(i.published_at.isoformat(), i.url, i.title[:60])

    asyncio.run(_main(" ".join(sys.argv[1:]) or "rocket launch"))
