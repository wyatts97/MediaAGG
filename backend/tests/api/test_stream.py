from app.api import stream


def test_stream_tiktok_fetches_once_then_serves_cache(authed, make_item, monkeypatch):
    calls = []

    def fake_fetch(url, stem, cookies):
        calls.append(url)
        path = stem.with_suffix(".mp4")
        path.write_bytes(b"0123456789" * 10)
        return path

    monkeypatch.setattr(stream, "fetch", fake_fetch)
    i = make_item(source="tiktok", media_type="video", url="https://www.tiktok.com/@a/video/1")
    r = authed.get(f"/api/items/{i}/stream")
    assert r.status_code == 200 and r.content.startswith(b"0123")
    r = authed.get(f"/api/items/{i}/stream", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and r.content == b"0123456789"
    assert calls == ["https://www.tiktok.com/@a/video/1"]  # second request hit the cache


def test_stream_archived_redirects_to_media(authed, make_item):
    i = make_item(source="tiktok", media_type="video", url="https://t/1",
                  archive_status="done", archive_path="/archive/x.mp4")
    r = authed.get(f"/api/items/{i}/stream", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == f"/media/{i}"


def test_stream_rejects_other_sources_and_reports_fetch_failure(authed, make_item, monkeypatch):
    yt = make_item(source="youtube", media_type="video", url="https://youtu.be/x")
    assert authed.get(f"/api/items/{yt}/stream").status_code == 404

    def boom(url, stem, cookies):
        raise RuntimeError("blocked")

    monkeypatch.setattr(stream, "fetch", boom)
    tt = make_item(source="tiktok", media_type="video", url="https://www.tiktok.com/@a/video/2")
    assert authed.get(f"/api/items/{tt}/stream").status_code == 502


def test_stream_requires_login(client):
    assert client.get("/api/items/1/stream").status_code == 401
