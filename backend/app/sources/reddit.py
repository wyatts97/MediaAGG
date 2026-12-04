import html
import time
from datetime import datetime, timezone

import httpx

from app.sources.base import RawItem, SourceError

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
OAUTH_SEARCH = "https://oauth.reddit.com/search"
PUBLIC_SEARCH = "https://www.reddit.com/search.json"
# Reddit asks for "<platform>:<app id>:<version>"; generic agents get blocked more often.
USER_AGENT = "linux:self-hosted-media-aggregator:0.2 (personal keyword monitor)"
VIDEO_DOMAINS = {"v.redd.it", "youtube.com", "youtu.be"}


def _media_type(d: dict) -> str:
    if d.get("is_video") or d.get("domain") in VIDEO_DOMAINS:
        return "video"
    if d.get("post_hint") == "image" or d.get("is_gallery"):
        return "image"
    return "text"


def _thumbnail(d: dict) -> str | None:
    try:
        url = d["preview"]["images"][0]["source"]["url"]
        if url:
            return html.unescape(url)
    except (KeyError, IndexError, TypeError):
        pass
    thumb = d.get("thumbnail") or ""
    return thumb if thumb.startswith("http") else None


class RedditSource:
    name = "reddit"
    using_fallback = False

    def __init__(self, client_id: str, client_secret: str, http: httpx.AsyncClient):
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http
        self._token: str | None = None
        self._token_expiry = 0.0

    async def _bearer(self) -> str:
        if self._token and time.monotonic() < self._token_expiry:
            return self._token
        try:
            resp = await self.http.post(
                TOKEN_URL,
                auth=(self.client_id, self.client_secret),
                data={"grant_type": "client_credentials"},
                headers={"User-Agent": USER_AGENT},
            )
        except httpx.HTTPError as e:
            raise SourceError(f"reddit token request failed: {type(e).__name__}") from e
        if resp.status_code >= 400:
            raise SourceError(f"reddit token http {resp.status_code}")
        try:
            body = resp.json()
            token = body["access_token"]
            ttl = int(body.get("expires_in", 3600))
        except (ValueError, KeyError, TypeError) as e:
            raise SourceError("reddit returned invalid token response") from e
        self._token = token
        self._token_expiry = time.monotonic() + max(ttl - 60, 0)
        return token

    async def search(self, query: str, since: datetime | None) -> list[RawItem]:
        headers = {"User-Agent": USER_AGENT}
        if self.client_id and self.client_secret:
            headers["Authorization"] = f"Bearer {await self._bearer()}"
            url = OAUTH_SEARCH
        else:
            url = PUBLIC_SEARCH
        params = {"q": query, "sort": "new", "t": "day", "limit": 50, "type": "link"}
        try:
            resp = await self.http.get(url, params=params, headers=headers)
        except httpx.HTTPError as e:
            raise SourceError(f"reddit request failed: {type(e).__name__}") from e
        if resp.status_code >= 400:
            raise SourceError(f"reddit http {resp.status_code}")
        try:
            children = resp.json()["data"]["children"]
        except (ValueError, KeyError, TypeError) as e:
            raise SourceError("reddit returned invalid json") from e

        items = []
        for child in children:
            d = child.get("data", {})
            if not all(d.get(k) for k in ("id", "permalink", "created_utc")):
                continue
            published = datetime.fromtimestamp(d["created_utc"], tz=timezone.utc)
            if since is not None and published < since:
                continue
            media_type = _media_type(d)
            width = height = duration = None
            if media_type == "video":
                rv = (d.get("media") or {}).get("reddit_video") or {}
                width, height = rv.get("width"), rv.get("height")
                duration = rv.get("duration")
            items.append(
                RawItem(
                    source_id=d["id"],
                    url=f"https://www.reddit.com{d['permalink']}",
                    title=html.unescape(d.get("title", "")),
                    author=d.get("author", ""),
                    published_at=published,
                    media_type=media_type,
                    thumbnail_url=_thumbnail(d),
                    width=width,
                    height=height,
                    duration_s=duration,
                )
            )
        return items
