from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.sources import x_accounts
from app.sources.base import NeedsSetup, SourceError
from app.sources.x import XSource

COOKIES = "auth_token=aaa; ct0=bbb"


def tweet(id_, user, text, date, media=...):
    t = SimpleNamespace(
        id=int(id_), id_str=id_, rawContent=text, date=date,
        user=SimpleNamespace(username=user),
    )
    if media is not ...:
        t.media = media
    return t


def video(thumb, w, h, millis):
    return SimpleNamespace(thumbnailUrl=thumb, width=w, height=h, duration=millis)


def photo(url, w, h):
    return SimpleNamespace(url=url, width=w, height=h)


def stub_search(src, tweets, record=None):
    async def fake(q, limit=-1, kv=None):
        if record is not None:
            record.append((q, limit, kv))
        for t in tweets:
            yield t

    src.api.search = fake


async def test_x_no_accounts_needs_setup(tmp_path):
    src = XSource(tmp_path / "x_accounts.db")
    with pytest.raises(NeedsSetup):
        await src.search("rockets", None)


async def test_x_inactive_only_needs_setup(tmp_path):
    pool = tmp_path / "x_accounts.db"
    await x_accounts.add(pool, "alice", COOKIES)
    await XSource(pool).api.pool.set_active("alice", False)
    with pytest.raises(NeedsSetup):
        await XSource(pool).search("rockets", None)


async def test_x_maps_media(tmp_path):
    pool = tmp_path / "x_accounts.db"
    await x_accounts.add(pool, "alice", COOKIES)
    src = XSource(pool)
    when = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    calls = []
    stub_search(src, [
        tweet("101", "vid_user", "watch this", when, SimpleNamespace(
            videos=[video("https://pbs.twimg.com/v.jpg", 1280, 720, 30500)],
            photos=[photo("https://pbs.twimg.com/p0.jpg", 1, 1)], animated=[])),
        tweet("102", "pic_user", "look", when, SimpleNamespace(
            videos=[], photos=[photo("https://pbs.twimg.com/p.jpg", 800, 600)])),
        tweet("103", "txt_user", "just words", when),  # no media attribute at all
    ], calls)

    items = await src.search("rocket launch", datetime(2026, 12, 1, 8, tzinfo=timezone.utc))

    assert calls == [("rocket launch since:2026-12-01", 50, {"product": "Latest"})]
    assert [i.media_type for i in items] == ["video", "image", "text"]
    v, p, t = items
    assert v.source_id == "101"
    assert v.url == "https://x.com/vid_user/status/101"
    assert v.author == "vid_user"
    assert v.title == "watch this"
    assert v.published_at == when
    assert v.thumbnail_url == "https://pbs.twimg.com/v.jpg"
    assert (v.width, v.height, v.duration_s) == (1280, 720, 30)
    assert p.thumbnail_url == "https://pbs.twimg.com/p.jpg"
    assert (p.width, p.height, p.duration_s) == (800, 600, None)
    assert t.url == "https://x.com/txt_user/status/103"
    assert t.thumbnail_url is None


async def test_x_filters_since_locally_and_makes_dates_aware(tmp_path):
    pool = tmp_path / "x_accounts.db"
    await x_accounts.add(pool, "alice", COOKIES)
    src = XSource(pool)
    calls = []
    stub_search(src, [
        tweet("1", "u", "new", datetime(2026, 12, 3, 12)),  # naive -> UTC
        tweet("2", "u", "old", datetime(2026, 11, 30, tzinfo=timezone.utc)),
    ], calls)
    items = await src.search("q", datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert [i.source_id for i in items] == ["1"]
    assert items[0].published_at.tzinfo is not None


async def test_x_no_since_omits_filter(tmp_path):
    pool = tmp_path / "x_accounts.db"
    await x_accounts.add(pool, "alice", COOKIES)
    src = XSource(pool)
    calls = []
    stub_search(src, [], calls)
    await src.search("rockets", None)
    assert calls[0][0] == "rockets"


async def test_x_search_error_is_source_error(tmp_path):
    pool = tmp_path / "x_accounts.db"
    await x_accounts.add(pool, "alice", COOKIES)
    src = XSource(pool)

    async def boom(q, limit=-1, kv=None):
        raise RuntimeError("auth_token=aaa leaked")
        yield  # pragma: no cover

    src.api.search = boom
    with pytest.raises(SourceError) as exc:
        await src.search("rockets", None)
    assert "aaa" not in str(exc.value)


async def test_x_accounts_add_list_remove(tmp_path):
    pool = tmp_path / "x_accounts.db"
    assert await x_accounts.list(pool) == []
    await x_accounts.add(pool, "alice", COOKIES)
    accounts = await x_accounts.list(pool)
    assert accounts == [{"username": "alice", "active": True, "last_used": None}]
    await x_accounts.remove(pool, "alice")
    assert await x_accounts.list(pool) == []


async def test_x_accounts_add_rejects_cookies_without_auth(tmp_path):
    with pytest.raises(ValueError):
        await x_accounts.add(tmp_path / "x_accounts.db", "bob", "foo=bar")
