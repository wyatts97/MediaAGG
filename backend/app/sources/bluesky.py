from datetime import datetime, timezone
from typing import Any, Callable

from atproto import AsyncClient
from atproto_client.exceptions import RequestErrorBase

from app.sources.base import NeedsSetup, RawItem, SourceError

PUBLIC_APPVIEW = "https://public.api.bsky.app"
AUTHED_BASE = "https://bsky.social"


def _default_factory(base_url: str) -> Any:
    return AsyncClient(base_url=base_url)


def _parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _media_type(embed: Any) -> str:
    t = getattr(embed, "py_type", "") or ""
    if t.startswith("app.bsky.embed.video"):
        return "video"
    if t.startswith("app.bsky.embed.images"):
        return "image"
    return "text"


def _thumbnail(embed: Any, media_type: str) -> str | None:
    if media_type == "video":
        return getattr(embed, "thumbnail", None)
    if media_type == "image":
        images = getattr(embed, "images", None) or []
        return images[0].thumb if images else None
    return None


class BlueskySource:
    name = "bluesky"
    using_fallback = False

    def __init__(
        self,
        handle: str,
        app_password: str,
        client_factory: Callable[[str], Any] = _default_factory,
    ):
        self.handle = handle
        self.app_password = app_password
        self._factory = client_factory
        self._client: Any = None

    @property
    def _authed(self) -> bool:
        return bool(self.handle and self.app_password)

    async def _get_client(self) -> Any:
        if self._client is None:
            client = self._factory(AUTHED_BASE if self._authed else PUBLIC_APPVIEW)
            if self._authed:
                await client.login(self.handle, self.app_password)
            self._client = client
        return self._client

    async def _search_once(self, params: dict[str, Any]) -> Any:
        client = await self._get_client()
        return await client.app.bsky.feed.search_posts(params)

    async def search(self, query: str, since: datetime | None) -> list[RawItem]:
        # Max page size: most posts are filtered out below (videos only).
        params: dict[str, Any] = {"q": query, "sort": "latest", "limit": 100}
        if since is not None:
            params["since"] = since.astimezone(timezone.utc).isoformat()
        try:
            try:
                resp = await self._search_once(params)
            except RequestErrorBase as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                if not (self._authed and status == 401):
                    raise
                # session expired: re-login once and retry
                self._client = None
                resp = await self._search_once(params)
        except RequestErrorBase as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            self._client = None
            if not self._authed and status in (401, 403):
                raise NeedsSetup("Bluesky search requires credentials") from e
            raise SourceError(f"bluesky http {status}") from e
        except Exception as e:
            self._client = None
            raise SourceError(f"bluesky request failed: {type(e).__name__}") from e

        items = []
        for post in resp.posts:
            embed = post.embed
            if embed is not None and not getattr(embed, "py_type", "").startswith(
                ("app.bsky.embed.video", "app.bsky.embed.images")
            ):
                embed = getattr(embed, "media", embed)  # recordWithMedia
            mtype = _media_type(embed)
            rec = post.record
            # Videos only: skip text posts, photo posts and replies.
            if mtype != "video" or getattr(rec, "reply", None) is not None:
                continue
            ratio = getattr(embed, "aspect_ratio", None)
            try:
                published = _parse_time(getattr(rec, "created_at", None) or "")
            except ValueError:
                try:
                    published = _parse_time(post.indexed_at)
                except (ValueError, TypeError, AttributeError):
                    continue
            items.append(
                RawItem(
                    source_id=post.uri.rsplit("/", 1)[-1],
                    url=f"https://bsky.app/profile/{post.author.handle}/post/"
                    f"{post.uri.rsplit('/', 1)[-1]}",
                    title=getattr(rec, "text", "") or "",
                    author=post.author.handle,
                    published_at=published,
                    media_type=mtype,
                    thumbnail_url=_thumbnail(embed, mtype),
                    width=ratio.width if ratio else None,
                    height=ratio.height if ratio else None,
                )
            )
        return items
