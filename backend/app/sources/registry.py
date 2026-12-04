"""Build source instances from settings, reusing them until their config changes.

The worker calls build_sources every loop; caching keeps Bluesky's logged-in
session, Reddit's token and the X pool alive across cycles.
"""
from pathlib import Path
from typing import Any, Callable

import httpx
from sqlalchemy.orm import Session

from app import settings_store
from app.sources.base import Source
from app.sources.bluesky import BlueskySource
from app.sources.reddit import RedditSource
from app.sources.tiktok import TikTokSource
from app.sources.x import XSource
from app.sources.youtube import YouTubeSource

X_POOL_FILE = "x_accounts.db"

# key tuples hold the http client itself (identity equality), so a new client rebuilds.
_cache: dict[str, tuple[tuple, Source]] = {}


def clear_cache() -> None:
    _cache.clear()


def _get_or_build(name: str, key: tuple, build: Callable[[], Any]) -> Source:
    cached = _cache.get(name)
    if cached is not None and cached[0] == key:
        return cached[1]
    source = build()
    _cache[name] = (key, source)
    return source


def build_sources(session: Session, data_dir: Path, http: httpx.AsyncClient) -> dict[str, Source]:
    def s(key: str) -> Any:
        return settings_store.get(session, key)

    yt_key = s("youtube.api_key")
    r_id, r_secret = s("reddit.client_id"), s("reddit.client_secret")
    bs_handle, bs_pw = s("bluesky.handle"), s("bluesky.app_password")
    ms_token, tt_cookies = s("tiktok.ms_token"), s("tiktok.cookies")
    pool_path = Path(data_dir) / X_POOL_FILE

    return {
        "youtube": _get_or_build(
            "youtube", (yt_key, http), lambda: YouTubeSource(yt_key, http)),
        "reddit": _get_or_build(
            "reddit", (r_id, r_secret, http), lambda: RedditSource(r_id, r_secret, http)),
        "bluesky": _get_or_build(
            "bluesky", (bs_handle, bs_pw), lambda: BlueskySource(bs_handle, bs_pw)),
        "tiktok": _get_or_build(
            "tiktok", (ms_token, tt_cookies), lambda: TikTokSource(ms_token, cookies=tt_cookies)),
        "x": _get_or_build("x", (str(pool_path),), lambda: XSource(pool_path)),
    }
