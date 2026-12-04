import html
import re
from datetime import datetime, timezone

import httpx

from app.sources.base import NeedsSetup, RawItem, SourceError

API = "https://www.googleapis.com/youtube/v3"
_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
SHORT_MAX_S = 60


def parse_duration(value: str) -> int:
    m = _DURATION.match(value or "")
    if not m:
        return 0
    d, h, mi, s = (int(g or 0) for g in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class YouTubeSource:
    name = "youtube"
    using_fallback = False

    def __init__(self, api_key: str, client: httpx.AsyncClient):
        self.api_key = api_key
        self.client = client

    async def _get(self, path: str, params: dict) -> dict:
        try:
            resp = await self.client.get(
                f"{API}/{path}", params={**params, "key": self.api_key}
            )
        except httpx.HTTPError as e:
            raise SourceError(f"youtube request failed: {type(e).__name__}") from e
        if resp.status_code == 403:
            try:
                errors = resp.json().get("error", {}).get("errors", [])
            except ValueError:
                errors = []
            if any(e.get("reason") == "quotaExceeded" for e in errors):
                raise SourceError("quota exceeded")
        if resp.status_code >= 400:
            raise SourceError(f"youtube http {resp.status_code}")
        try:
            return resp.json()
        except ValueError as e:
            raise SourceError("youtube returned invalid json") from e

    async def search(self, query: str, since: datetime | None) -> list[RawItem]:
        if not self.api_key:
            raise NeedsSetup("YouTube API key not configured")
        params = {
            "part": "snippet",
            "type": "video",
            "order": "date",
            "maxResults": 25,
            "q": query,
        }
        if since is not None:
            params["publishedAfter"] = (
                since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            )
        found = await self._get("search", params)
        hits = found.get("items", [])
        if not hits:
            return []
        ids = [h["id"]["videoId"] for h in hits]
        details = await self._get(
            "videos", {"part": "contentDetails,snippet", "id": ",".join(ids)}
        )
        durations = {
            v["id"]: parse_duration(v.get("contentDetails", {}).get("duration", ""))
            for v in details.get("items", [])
        }
        items = []
        for h in hits:
            vid = h["id"]["videoId"]
            sn = h["snippet"]
            dur = durations.get(vid)
            short = dur is not None and dur <= SHORT_MAX_S
            thumbs = sn.get("thumbnails", {})
            items.append(
                RawItem(
                    source_id=vid,
                    url=f"https://www.youtube.com/watch?v={vid}",
                    title=html.unescape(sn["title"]),
                    author=sn.get("channelTitle", ""),
                    published_at=_parse_time(sn["publishedAt"]),
                    media_type="video",
                    thumbnail_url=(thumbs.get("high") or {}).get("url"),
                    embed_url=f"https://www.youtube.com/embed/{vid}",
                    width=1080 if short else 1280,
                    height=1920 if short else 720,
                    duration_s=dur,
                )
            )
        return items
