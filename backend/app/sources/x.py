from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import twscrape

from app.sources.base import NeedsSetup, RawItem, SourceError


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


# X search operators: videos only, no replies or retweets (also enforced in _map_tweet).
QUERY_FILTERS = "filter:videos -filter:replies -filter:retweets"


def _best_mp4(video: Any) -> str | None:
    """Highest-bitrate MP4 variant; plays directly in a <video> tag in the web UI."""
    variants = [
        v for v in getattr(video, "variants", None) or []
        if getattr(v, "contentType", "") == "video/mp4" and getattr(v, "url", None)
    ]
    if not variants:
        return None
    return max(variants, key=lambda v: getattr(v, "bitrate", 0) or 0).url


def _map_tweet(tweet: Any) -> RawItem | None:
    """Map a tweet to an item, or None unless it is an original post with a video."""
    if getattr(tweet, "inReplyToTweetId", None) or getattr(tweet, "retweetedTweet", None):
        return None
    media = getattr(tweet, "media", None)
    videos = getattr(media, "videos", None) or []
    if not videos:
        return None  # text, photo and GIF posts are skipped
    try:
        tweet_id = str(getattr(tweet, "id_str", None) or tweet.id)
        user = tweet.user.username
        published = _aware(tweet.date)
    except (AttributeError, TypeError):
        return None
    v = videos[0]
    millis = getattr(v, "duration", None)
    return RawItem(
        source_id=tweet_id,
        url=f"https://x.com/{user}/status/{tweet_id}",
        title=getattr(tweet, "rawContent", "") or "",
        author=user,
        published_at=published,
        media_type="video",
        thumbnail_url=getattr(v, "thumbnailUrl", None),
        embed_url=_best_mp4(v),
        width=getattr(v, "width", None),
        height=getattr(v, "height", None),
        duration_s=int(millis) // 1000 if millis is not None else None,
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
        q = f"{query} {QUERY_FILTERS}"
        if since_utc:
            q += f" since:{since_utc:%Y-%m-%d}"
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
