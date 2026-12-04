import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import respx

from app.sources.base import NeedsSetup, SourceError
from app.sources.youtube import YouTubeSource

FIX = Path(__file__).parent.parent / "fixtures"
SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def load(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_maps_fields():
    search = respx.get(SEARCH_URL).mock(
        return_value=httpx.Response(200, json=load("youtube_search.json"))
    )
    videos = respx.get(VIDEOS_URL).mock(
        return_value=httpx.Response(200, json=load("youtube_videos.json"))
    )
    async with httpx.AsyncClient() as client:
        src = YouTubeSource("KEY", client)
        since = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        items = await src.search("rust", since)

    assert src.name == "youtube" and src.using_fallback is False
    assert len(items) == 3
    p = search.calls[0].request.url.params
    assert p["q"] == "rust" and p["type"] == "video" and p["order"] == "date"
    assert p["maxResults"] == "25" and p["part"] == "snippet" and p["key"] == "KEY"
    assert p["publishedAfter"] == "2026-12-01T00:00:00Z"
    v = videos.calls[0].request.url.params
    assert v["part"] == "contentDetails,snippet"
    assert v["id"] == "aaaaaaaaaaa,bbbbbbbbbbb,ccccccccccc"

    a, b, c = items
    assert a.source_id == "aaaaaaaaaaa"
    assert a.url == "https://www.youtube.com/watch?v=aaaaaaaaaaa"
    assert a.title == "Rust in 100 seconds" and a.author == "Fireship"
    assert a.published_at == datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    assert a.media_type == "video"
    assert a.embed_url == "https://www.youtube.com/embed/aaaaaaaaaaa"
    assert a.thumbnail_url == "https://i.ytimg.com/vi/aaaaaaaaaaa/high.jpg"
    assert a.duration_s == 754 and (a.width, a.height) == (1280, 720)
    assert b.duration_s == 45 and (b.width, b.height) == (1080, 1920)
    assert b.height > b.width
    assert c.duration_s == 3723 and (c.width, c.height) == (1280, 720)


@respx.mock
async def test_no_since_omits_published_after_and_empty_skips_videos():
    search = respx.get(SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"kind": "youtube#searchListResponse", "items": []})
    )
    videos = respx.get(VIDEOS_URL).mock(return_value=httpx.Response(200, json={}))
    async with httpx.AsyncClient() as client:
        items = await YouTubeSource("KEY", client).search("x", None)
    assert items == []
    assert "publishedAfter" not in search.calls[0].request.url.params
    assert not videos.called


async def test_empty_key_needs_setup():
    async with httpx.AsyncClient() as client:
        with pytest.raises(NeedsSetup):
            await YouTubeSource("", client).search("x", None)


@respx.mock
async def test_quota_error():
    body = {"error": {"code": 403, "errors": [{"reason": "quotaExceeded"}]}}
    respx.get(SEARCH_URL).mock(return_value=httpx.Response(403, json=body))
    async with httpx.AsyncClient() as client:
        with pytest.raises(SourceError, match="quota exceeded"):
            await YouTubeSource("KEY", client).search("x", None)


@respx.mock
async def test_other_http_error_and_network_error():
    respx.get(SEARCH_URL).mock(return_value=httpx.Response(500, text="boom"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(SourceError, match="500"):
            await YouTubeSource("KEY", client).search("x", None)
    respx.get(SEARCH_URL).mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(SourceError):
            await YouTubeSource("KEY", client).search("x", None)
