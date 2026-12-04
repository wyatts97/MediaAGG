import httpx
import pytest

from app import settings_store
from app.sources import registry
from app.sources.bluesky import BlueskySource
from app.sources.reddit import RedditSource
from app.sources.tiktok import TikTokSource
from app.sources.x import XSource
from app.sources.youtube import YouTubeSource


@pytest.fixture(autouse=True)
def clear_cache():
    registry.clear_cache()
    yield
    registry.clear_cache()


@pytest.fixture
async def http():
    async with httpx.AsyncClient() as client:
        yield client


async def test_build_sources_reads_credentials(session, tmp_path, http):
    settings_store.set(session, "youtube.api_key", "yt-key")
    settings_store.set(session, "reddit.client_id", "rid")
    settings_store.set(session, "reddit.client_secret", "rsecret")
    settings_store.set(session, "bluesky.handle", "me.bsky.social")
    settings_store.set(session, "bluesky.app_password", "app-pw")
    settings_store.set(session, "tiktok.ms_token", "mstok")

    sources = registry.build_sources(session, tmp_path, http)

    assert set(sources) == {"youtube", "reddit", "bluesky", "tiktok", "x"}
    assert isinstance(sources["youtube"], YouTubeSource)
    assert sources["youtube"].api_key == "yt-key"
    assert sources["youtube"].client is http
    assert isinstance(sources["reddit"], RedditSource)
    assert (sources["reddit"].client_id, sources["reddit"].client_secret) == ("rid", "rsecret")
    assert isinstance(sources["bluesky"], BlueskySource)
    assert sources["bluesky"].handle == "me.bsky.social"
    assert isinstance(sources["tiktok"], TikTokSource)
    assert sources["tiktok"].ms_token == "mstok"
    assert isinstance(sources["x"], XSource)
    assert sources["x"].pool_path == tmp_path / "x_accounts.db"
    for name, src in sources.items():
        assert src.name == name


async def test_build_sources_caches_until_config_changes(session, tmp_path, http):
    first = registry.build_sources(session, tmp_path, http)
    second = registry.build_sources(session, tmp_path, http)
    assert all(second[k] is first[k] for k in first)

    settings_store.set(session, "bluesky.handle", "new.bsky.social")
    third = registry.build_sources(session, tmp_path, http)
    assert third["bluesky"] is not first["bluesky"]
    assert third["bluesky"].handle == "new.bsky.social"
    assert all(third[k] is first[k] for k in first if k != "bluesky")
