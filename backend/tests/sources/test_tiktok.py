import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.sources.base import SourceError
from app.sources.tiktok import TikTokSource, extract_items

FIX = Path(__file__).parent.parent / "fixtures"


def payload(name="tiktok_search.json"):
    return json.loads((FIX / name).read_text())


def make_source(browser=None, browser_seq=None, browser_error=None,
                api_items=None, api_error=None):
    """browser: items returned on every call; browser_seq: one list per call."""
    src = TikTokSource(ms_token="tok")
    calls = {"browser": [], "api": []}

    async def fake_browser(query):
        calls["browser"].append(query)
        if browser_error is not None:
            raise browser_error
        if browser_seq is not None:
            return browser_seq.pop(0)
        return browser or []

    async def fake_api(tag):
        calls["api"].append(tag)
        if api_error is not None:
            raise api_error
        return api_items or []

    src._search_browser = fake_browser
    src._search_tiktokapi = fake_api
    return src, calls


async def test_tiktok_browser_maps_items():
    src, calls = make_source(browser=extract_items(payload()))
    items = await src.search("rocket launch", None)

    assert calls == {"browser": ["rocket launch"], "api": []}
    assert src.using_fallback is False
    assert [i.source_id for i in items] == [
        "7440000000000000001", "7440000000000000002", "7300000000000000003"]
    first = items[0]
    assert first.url == "https://www.tiktok.com/@spacefan/video/7440000000000000001"
    assert first.embed_url == "https://www.tiktok.com/player/v1/7440000000000000001?autoplay=1&description=1"
    assert first.title == "Rocket launch at dawn #space"
    assert first.author == "spacefan"
    assert first.media_type == "video"
    assert first.published_at == datetime(2025, 12, 4, tzinfo=timezone.utc)
    assert first.thumbnail_url == "https://p16-sign.tiktokcdn.com/cover1.jpeg"
    assert (first.width, first.height, first.duration_s) == (576, 1024, 23)
    # string createTime and empty desc are tolerated
    assert items[1].published_at == datetime(2025, 12, 4, 1, 0, tzinfo=timezone.utc)
    assert items[1].title == ""


def test_extract_items_handles_general_endpoint_shape():
    items = extract_items(payload("tiktok_general.json"))
    assert [i["id"] for i in items] == ["7440000000000000009"]


async def test_tiktok_fallback_on_error_sets_flag():
    src, calls = make_source(
        browser_error=RuntimeError("chrome missing"),
        api_items=extract_items(payload())[:1],
    )
    items = await src.search("rockets", None)

    assert calls == {"browser": ["rockets"], "api": ["rockets"]}
    assert src.using_fallback is True
    assert [i.source_id for i in items] == ["7440000000000000001"]


async def test_tiktok_successful_primary_clears_fallback_flag():
    src, _ = make_source(browser=extract_items(payload()))
    src.using_fallback = True
    await src.search("rockets", None)
    assert src.using_fallback is False


async def test_tiktok_hashtag_goes_to_fallback():
    src, calls = make_source(
        browser=extract_items(payload()), api_items=extract_items(payload())[:2])
    items = await src.search("#rocketlaunch", None)

    assert calls == {"browser": [], "api": ["rocketlaunch"]}
    assert src.using_fallback is True
    assert len(items) == 2


async def test_tiktok_multiword_error_reraises_when_fallback_inapplicable():
    src, calls = make_source(browser_error=RuntimeError("boom ms_token=SECRETXYZ"))
    with pytest.raises(SourceError) as exc:
        await src.search("rocket launch", None)
    assert calls["api"] == []
    assert "SECRETXYZ" not in str(exc.value)


async def test_tiktok_fallback_error_is_source_error():
    src, _ = make_source(
        browser_error=RuntimeError("boom"), api_error=ValueError("ms_token=SECRETXYZ bad"))
    with pytest.raises(SourceError) as exc:
        await src.search("rockets", None)
    assert "SECRETXYZ" not in str(exc.value)


async def test_tiktok_filters_since():
    src, _ = make_source(browser=extract_items(payload()))
    since = datetime(2025, 1, 1, tzinfo=timezone.utc)
    items = await src.search("rocket launch", since)
    assert [i.source_id for i in items] == ["7440000000000000001", "7440000000000000002"]


async def test_tiktok_empty_twice_after_results_falls_back():
    full = extract_items(payload())
    src, calls = make_source(browser_seq=[full, [], []], api_items=full[:1])

    assert len(await src.search("rockets", None)) == 3
    assert await src.search("rockets", None) == []  # first empty: no fallback yet
    assert src.using_fallback is False
    items = await src.search("rockets", None)  # second consecutive empty
    assert src.using_fallback is True
    assert calls["api"] == ["rockets"]
    assert [i.source_id for i in items] == ["7440000000000000001"]


async def test_tiktok_empty_without_prior_results_does_not_fall_back():
    src, calls = make_source(browser_seq=[[], [], []])
    for _ in range(3):
        assert await src.search("rockets", None) == []
    assert calls["api"] == []
    assert src.using_fallback is False


def test_tiktok_skips_malformed_items():
    from app.sources.tiktok import map_item

    assert map_item({"id": "1"}) is None
    assert map_item({"desc": "x", "author": {"uniqueId": "a"}, "createTime": 1}) is None


# --- browser capture with a fake Playwright (offline) ---

class FakeResponse:
    def __init__(self, url, body):
        self.url, self._body = url, body

    async def json(self):
        return self._body


class FakePage:
    def __init__(self, responses):
        self.responses, self.handlers, self.goto_url = responses, [], None

    def on(self, event, cb):
        assert event == "response"
        self.handlers.append(cb)

    async def goto(self, url, **kw):
        self.goto_url = url
        for r in self.responses:
            for cb in self.handlers:
                cb(r)

    async def wait_for_event(self, event, predicate=None, timeout=None):
        for r in self.responses:
            if predicate(r):
                return r
        raise TimeoutError("no matching response")

    async def wait_for_timeout(self, ms):
        pass


class FakeContext:
    def __init__(self, page):
        self.page, self.cookies = page, []

    async def add_cookies(self, cookies):
        self.cookies.append(cookies)

    async def new_page(self):
        return self.page


class FakeBrowser:
    def __init__(self, context):
        self.context, self.closed = context, False

    async def new_context(self):
        return self.context

    async def close(self):
        self.closed = True


class FakePlaywright:
    def __init__(self, responses):
        self.page = FakePage(responses)
        self.context = FakeContext(self.page)
        self.browser = FakeBrowser(self.context)
        self.launches = []
        self.chromium = self

    async def launch(self, **kw):
        self.launches.append(kw)
        return self.browser

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


ITEM_URL = "https://www.tiktok.com/api/search/item/full/?keyword=x"


def browser_source(responses, ms_token="", **kw):
    pw = FakePlaywright(responses)
    return TikTokSource(ms_token=ms_token, playwright_factory=lambda: pw, **kw), pw


async def test_tiktok_browser_capture_parses_intercepted_json():
    src, pw = browser_source([
        FakeResponse("https://www.tiktok.com/api/search/suggest/guide/", {"x": 1}),
        FakeResponse(ITEM_URL, payload()),
    ], headless=True)
    items = await src.search("rocket launch", None)
    assert len(items) == 3
    assert pw.page.goto_url == "https://www.tiktok.com/search/video?q=rocket%20launch"
    assert pw.launches == [{"channel": "chrome", "headless": True}]
    assert pw.browser.closed


async def test_tiktok_no_api_response_raises_blocked():
    src, pw = browser_source(
        [FakeResponse("https://www.tiktok.com/api/search/user/preview/", {})])
    with pytest.raises(SourceError, match="not reached"):
        await src.search("rocket launch", None)  # multi-word: no fallback
    assert pw.browser.closed


async def test_tiktok_blocked_single_token_falls_back():
    src, _ = browser_source([])
    api_calls = []

    async def fake_api(tag):
        api_calls.append(tag)
        return extract_items(payload())[:1]

    src._search_tiktokapi = fake_api
    items = await src.search("rockets", None)
    assert api_calls == ["rockets"]
    assert src.using_fallback is True
    assert len(items) == 1


async def test_tiktok_empty_api_response_is_genuine_zero():
    src, _ = browser_source([FakeResponse(ITEM_URL, {"status_code": 0, "item_list": []})])
    assert await src.search("rocket launch", None) == []
    assert src.using_fallback is False


async def test_tiktok_ms_token_cookie_added():
    src, pw = browser_source([FakeResponse(ITEM_URL, payload())], ms_token="ms123")
    await src.search("rocket launch", None)
    assert pw.context.cookies == [[{
        "name": "msToken", "value": "ms123", "domain": ".tiktok.com", "path": "/"}]]

    src, pw = browser_source([FakeResponse(ITEM_URL, payload())], ms_token="")
    await src.search("rocket launch", None)
    assert pw.context.cookies == []


async def test_tiktok_headless_env(monkeypatch):
    monkeypatch.delenv("TIKTOK_HEADLESS", raising=False)
    assert TikTokSource("").headless is True
    monkeypatch.setenv("TIKTOK_HEADLESS", "0")
    src, pw = browser_source([FakeResponse(ITEM_URL, payload())])
    assert src.headless is False
    await src.search("rocket launch", None)
    assert pw.launches[0]["headless"] is False
    monkeypatch.setenv("TIKTOK_HEADLESS", "1")
    assert TikTokSource("").headless is True
    assert TikTokSource("", headless=False).headless is False


def test_parse_cookies_accepts_netscape_header_and_json():
    from app.sources.tiktok import parse_cookies

    txt = ("# Netscape HTTP Cookie File\n"
           ".tiktok.com\tTRUE\t/\tTRUE\t0\tsessionid\tabc\n"
           "#HttpOnly_.tiktok.com\tTRUE\t/\tTRUE\t0\tsid_tt\tdef\n")
    assert [(c["name"], c["value"]) for c in parse_cookies(txt)] == [("sessionid", "abc"), ("sid_tt", "def")]
    assert parse_cookies("Cookie: sessionid=a; msToken=x=y")[1]["value"] == "x=y"
    assert parse_cookies('[{"name": "sessionid", "value": "q"}]')[0]["domain"] == ".tiktok.com"
