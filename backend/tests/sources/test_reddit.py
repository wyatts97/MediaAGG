import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import respx

from app.sources.base import SourceError
from app.sources.reddit import RedditSource

FIX = Path(__file__).parent.parent / "fixtures"
PUBLIC = "https://www.reddit.com/search.json"
OAUTH = "https://oauth.reddit.com/search"
TOKEN = "https://www.reddit.com/api/v1/access_token"
SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)


def listing():
    return json.loads((FIX / "reddit_search.json").read_text())


@respx.mock
async def test_reddit_media_types():
    respx.get(PUBLIC).mock(return_value=httpx.Response(200, json=listing()))
    async with httpx.AsyncClient() as http:
        src = RedditSource("", "", http)
        items = await src.search("cats", SINCE)
    assert src.name == "reddit" and src.using_fallback is False
    assert [i.source_id for i in items] == ["vid1", "img1", "gal1", "txt1"]
    vid, img, gal, txt = items
    assert [i.media_type for i in items] == ["video", "image", "image", "text"]
    assert vid.title == "Cats & dogs video"
    assert vid.url == "https://www.reddit.com/r/test/comments/vid1/slug/"
    assert vid.author == "u_vid1"
    assert (vid.width, vid.height, vid.duration_s) == (720, 1280, 30)
    assert vid.thumbnail_url == "https://b.thumbs.redditmedia.com/vid.jpg"
    assert vid.published_at == datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    assert img.thumbnail_url == "https://preview.redd.it/img.jpg?width=640&s=abc"
    assert gal.thumbnail_url is None and txt.thumbnail_url is None


@respx.mock
async def test_reddit_public_when_no_creds():
    route = respx.get(PUBLIC).mock(return_value=httpx.Response(200, json=listing()))
    token = respx.post(TOKEN).mock(return_value=httpx.Response(200, json={}))
    async with httpx.AsyncClient() as http:
        await RedditSource("", "", http).search("cats", None)
    assert route.called and not token.called
    req = route.calls[0].request
    p = req.url.params
    assert (p["q"], p["sort"], p["t"], p["limit"], p["type"]) == (
        "cats", "new", "day", "50", "link")
    assert req.headers["user-agent"].startswith("linux:self-hosted-media-aggregator:")


@respx.mock
async def test_reddit_oauth_token_cached():
    token = respx.post(TOKEN).mock(return_value=httpx.Response(
        200, json={"access_token": "tok", "expires_in": 3600}))
    route = respx.get(OAUTH).mock(return_value=httpx.Response(200, json=listing()))
    async with httpx.AsyncClient() as http:
        src = RedditSource("cid", "secret", http)
        await src.search("a", None)
        await src.search("b", None)
    assert token.call_count == 1 and route.call_count == 2
    assert route.calls[0].request.headers["authorization"] == "Bearer tok"
    assert b"grant_type=client_credentials" in token.calls[0].request.content
    assert token.calls[0].request.headers["authorization"].startswith("Basic ")


@respx.mock
async def test_reddit_errors_do_not_leak_secrets():
    respx.post(TOKEN).mock(return_value=httpx.Response(401, json={}))
    async with httpx.AsyncClient() as http:
        with pytest.raises(SourceError) as e:
            await RedditSource("cid", "s3cret", http).search("a", None)
    assert "s3cret" not in str(e.value)
    respx.get(PUBLIC).mock(return_value=httpx.Response(500))
    async with httpx.AsyncClient() as http:
        with pytest.raises(SourceError, match="500"):
            await RedditSource("", "", http).search("a", None)
    respx.get(PUBLIC).mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(SourceError):
            await RedditSource("", "", http).search("a", None)


@respx.mock
async def test_reddit_skips_malformed_children():
    data = listing()
    data["data"]["children"] += [
        {"kind": "t3", "data": {"title": "no id", "permalink": "/x", "created_utc": 1796205600.0}},
        {"kind": "t3", "data": {"id": "z", "title": "no permalink", "created_utc": 1796205600.0}},
        {"kind": "t3", "data": {"id": "y", "title": "no time", "permalink": "/y"}},
    ]
    respx.get(PUBLIC).mock(return_value=httpx.Response(200, json=data))
    async with httpx.AsyncClient() as http:
        items = await RedditSource("", "", http).search("cats", SINCE)
    assert [i.source_id for i in items] == ["vid1", "img1", "gal1", "txt1"]
