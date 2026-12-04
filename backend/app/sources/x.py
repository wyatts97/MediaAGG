from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import twscrape

from app.sources.base import NeedsSetup, RawItem, SourceError


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _map_tweet(tweet: Any) -> RawItem | None:
    try:
        tweet_id = str(getattr(tweet, "id_str", None) or tweet.id)
        user = tweet.user.username
        published = _aware(tweet.date)
    except (AttributeError, TypeError):
        return None
    media = getattr(tweet, "media", None)
    videos = getattr(media, "videos", None) or []
    photos = getattr(media, "photos", None) or []
    thumb = width = height = duration = None
    if videos:
        mtype, v = "video", videos[0]
        thumb = getattr(v, "thumbnailUrl", None)
        width, height = getattr(v, "width", None), getattr(v, "height", None)
        millis = getattr(v, "duration", None)
        duration = int(millis) // 1000 if millis is not None else None
    elif photos:
        mtype, p = "image", photos[0]
        thumb = getattr(p, "url", None)
        width, height = getattr(p, "width", None), getattr(p, "height", None)
    else:
        mtype = "text"
    return RawItem(
        source_id=tweet_id,
        url=f"https://x.com/{user}/status/{tweet_id}",
        title=getattr(tweet, "rawContent", "") or "",
        author=user,
        published_at=published,
        media_type=mtype,
        thumbnail_url=thumb,
        width=width,
        height=height,
        duration_s=duration,
    )


class XSource:
    name = "x"
    using_fallback = False

    def __init__(self, pool_path: Path):
        self.pool_path = pool_path
        # raise_when_no_account: never block the worker waiting out rate limits.
        self.api = twscrape.API(str(pool_path), raise_when_no_account=True)

    async def search(self, query: str, since: datetime | None) -> list[RawItem]:
        try:
            stats = await self.api.pool.stats()
        except Exception as e:
            raise SourceError(f"x account pool unreadable: {type(e).__name__}") from e
        if not stats.get("active"):
            raise NeedsSetup("No active X accounts in the pool")

        since_utc = since.astimezone(timezone.utc) if since is not None else None
        q = f"{query} since:{since_utc:%Y-%m-%d}" if since_utc else query
        items: list[RawItem] = []
        try:
            async for tweet in self.api.search(q, limit=50, kv={"product": "Latest"}):
                item = _map_tweet(tweet)
                if item is None:
                    continue
                if since_utc is not None and item.published_at < since_utc:
                    continue
                items.append(item)
        except Exception as e:
            raise SourceError(f"x search failed: {type(e).__name__}") from e
        return items
