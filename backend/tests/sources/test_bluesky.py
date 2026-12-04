import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from atproto import models
from atproto_client.exceptions import NetworkError, RequestErrorBase, UnauthorizedError

from app.sources.base import NeedsSetup, SourceError
from app.sources.bluesky import PUBLIC_APPVIEW, BlueskySource

FIX = Path(__file__).parent.parent / "fixtures"


class FakeClient:
    def __init__(self, base_url, result=None, error=None, errors=()):
        self.base_url, self.result, self.error = base_url, result, error
        self.errors = list(errors)
        self.logins, self.params = [], None
        self.app = SimpleNamespace(bsky=SimpleNamespace(
            feed=SimpleNamespace(search_posts=self.search_posts)))

    async def login(self, handle, password):
        self.logins.append((handle, password))

    async def search_posts(self, params):
        self.params = params
        if self.errors:
            raise self.errors.pop(0)
        if self.error:
            raise self.error
        return self.result


def response():
    data = json.loads((FIX / "bluesky_search.json").read_text())
    return models.AppBskyFeedSearchPosts.Response.model_validate(data)


def make(handle="", pw="", **kw):
    holder = {"made": 0}

    def factory(base_url):
        holder["made"] += 1
        holder["c"] = FakeClient(base_url, **kw)
        return holder["c"]

    return BlueskySource(handle, pw, client_factory=factory), holder


def err(cls, status):
    return cls(SimpleNamespace(status_code=status, content=b""))


async def test_bluesky_maps_video_embed():
    src, h = make(result=response())
    since = datetime(2026, 12, 1, tzinfo=timezone.utc)
    items = await src.search("cats", since)
    assert src.name == "bluesky" and src.using_fallback is False
    assert h["c"].base_url == PUBLIC_APPVIEW == "https://public.api.bsky.app"
    assert h["c"].logins == []
    assert h["c"].params == {"q": "cats", "sort": "latest", "limit": 100,
                             "since": "2026-12-01T00:00:00+00:00"}
    (vid,) = items  # image and text posts are dropped: videos only
    assert vid.media_type == "video"
    assert vid.source_id == "3kvid"
    assert vid.url == "https://bsky.app/profile/alice.bsky.social/post/3kvid"
    assert vid.title == "video post" and vid.author == "alice.bsky.social"
    assert vid.published_at == datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
    assert (vid.width, vid.height) == (9, 16)
    assert vid.thumbnail_url == "https://video.bsky.app/t.jpg"


async def test_bluesky_skips_video_replies():
    r = response()
    r.posts[0].record.reply = SimpleNamespace(parent=None, root=None)
    src, _ = make(result=r)
    assert await src.search("x", None) == []


async def test_bluesky_logs_in_with_credentials():
    src, h = make("me.bsky.social", "pw", result=response())
    await src.search("x", None)
    assert h["c"].logins == [("me.bsky.social", "pw")]
    assert "since" not in h["c"].params


@pytest.mark.parametrize("status,cls", [(401, UnauthorizedError), (403, RequestErrorBase)])
async def test_bluesky_unauth_refused_needs_setup(status, cls):
    src, _ = make(error=err(cls, status))
    with pytest.raises(NeedsSetup):
        await src.search("x", None)


async def test_bluesky_errors_become_source_error():
    src, _ = make("h", "secretpw", error=err(NetworkError, 502))
    with pytest.raises(SourceError) as e:
        await src.search("x", None)
    assert not isinstance(e.value, NeedsSetup) and "secretpw" not in str(e.value)
    src, _ = make("h", "pw", error=err(UnauthorizedError, 401))
    with pytest.raises(SourceError) as e:  # authed 401 = bad creds, not unauth
        await src.search("x", None)
    assert not isinstance(e.value, NeedsSetup)


async def test_bluesky_bad_created_at_falls_back_then_skips():
    r = response()
    r.posts[0].record.created_at = "not-a-date"
    r.posts[1].record.created_at = "bad"
    r.posts[1].indexed_at = "also bad"
    src, _ = make(result=r)
    items = await src.search("x", None)
    assert [i.source_id for i in items] == ["3kvid"]
    assert items[0].published_at == datetime(2026, 12, 3, 10, 0, 1, tzinfo=timezone.utc)


async def test_bluesky_client_and_login_reused_across_searches():
    src, h = make("me", "pw", result=response())
    await src.search("a", None)
    await src.search("b", None)
    assert h["made"] == 1 and h["c"].logins == [("me", "pw")]


async def test_bluesky_relogin_once_on_401_when_authed():
    h = {}
    first = None  # first client fails once; the retry gets a fresh, logged-in client

    def factory(base_url):
        nonlocal first
        c = FakeClient(base_url, result=response(),
                       errors=[err(UnauthorizedError, 401)] if first is None else [])
        first = first or c
        h["clients"] = h.get("clients", []) + [c]
        return c

    src = BlueskySource("me", "pw", client_factory=factory)
    items = await src.search("a", None)
    assert len(items) == 1 and len(h["clients"]) == 2
    assert h["clients"][1].logins == [("me", "pw")]
