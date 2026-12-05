from datetime import datetime, timezone

from app.models import Item, Keyword, SourceState


def test_requires_login(client):
    assert client.get("/api/items").status_code == 401
    assert client.get("/api/keywords").status_code == 401
    assert client.post("/api/login", json={"password": "nope"}).status_code == 401


def test_login_with_env_password(client):
    r = client.post("/api/login", json={"password": "pw-secret-1"})
    assert r.status_code == 204
    assert "session" in r.cookies
    assert client.get("/api/items").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/items").status_code == 401


def test_change_password(authed, client):
    assert authed.put("/api/password", json={"current": "bad", "new": "newpassword1"}).status_code == 401
    assert authed.put("/api/password", json={"current": "pw-secret-1", "new": "short"}).status_code == 400
    assert authed.put("/api/password", json={"current": "pw-secret-1", "new": "newpassword1"}).status_code == 204
    client.cookies.clear()
    assert client.post("/api/login", json={"password": "pw-secret-1"}).status_code == 401
    assert client.post("/api/login", json={"password": "newpassword1"}).status_code == 204


def test_items_filter_by_source_and_keyword(authed, make_item, make_keyword):
    k = make_keyword("cats")
    a = make_item(source="reddit", keyword_ids=[k])
    make_item(source="youtube")
    make_item(source="reddit", hidden=True, keyword_ids=[k])
    ids = [i["id"] for i in authed.get("/api/items?source=reddit").json()["items"]]
    assert len(ids) == 1 and ids == [a]
    body = authed.get(f"/api/items?keyword_id={k}").json()
    assert [i["id"] for i in body["items"]] == [a]
    assert body["items"][0]["keywords"] == [{"id": k, "text": "cats"}]
    assert body["items"][0]["media_url"] is None


def test_items_unseen_and_media_url(authed, make_item):
    a = make_item(seen=True)
    b = make_item(media_type="video", archive_status="done", archive_path="x")
    items = authed.get("/api/items?unseen=true").json()["items"]
    assert [i["id"] for i in items] == [b]
    assert items[0]["media_url"] == f"/media/{b}"
    assert a not in [i["id"] for i in items]


def test_items_fts_search(authed, make_item):
    a = make_item(title="Funny cat video")
    make_item(title="Dog stuff")
    assert [i["id"] for i in authed.get("/api/items?q=cat").json()["items"]] == [a]
    # punctuation must not cause FTS syntax errors
    assert authed.get('/api/items?q=cat" AND (').status_code == 200
    assert len(authed.get("/api/items?q=").json()["items"]) == 2


def test_items_pagination_cursor(authed, make_item):
    ids = [make_item() for _ in range(5)]
    r1 = authed.get("/api/items?limit=2").json()
    assert [i["id"] for i in r1["items"]] == ids[::-1][:2]
    assert r1["next_cursor"]
    r2 = authed.get(f"/api/items?limit=2&cursor={r1['next_cursor']}").json()
    assert [i["id"] for i in r2["items"]] == ids[::-1][2:4]
    r3 = authed.get(f"/api/items?limit=2&cursor={r2['next_cursor']}").json()
    assert [i["id"] for i in r3["items"]] == ids[::-1][4:]
    assert r3["next_cursor"] is None
    assert authed.get("/api/items?limit=101").status_code == 422


def test_seen_and_hide(authed, make_item, session):
    a = make_item()
    assert authed.post(f"/api/items/{a}/seen").status_code == 204
    assert authed.post(f"/api/items/{a}/hide").status_code == 204
    session.expire_all()
    it = session.get(Item, a)
    assert it.seen and it.hidden
    assert authed.post("/api/items/9999/seen").status_code == 404


def test_archive_now_on_failed_requeues(authed, make_item, session):
    a = make_item(media_type="video", archive_status="failed", archive_error="boom")
    assert authed.post(f"/api/items/{a}/archive").status_code == 204
    session.expire_all()
    assert session.get(Item, a).archive_status == "queued"


def test_archive_now_image_409(authed, make_item):
    a = make_item(media_type="image")
    assert authed.post(f"/api/items/{a}/archive").status_code == 409


def test_keyword_soft_delete_keeps_items(authed, make_item, make_keyword, session):
    k = make_keyword("cats")
    a = make_item(keyword_ids=[k])
    assert authed.delete(f"/api/keywords/{k}").status_code == 204
    assert authed.get("/api/keywords").json() == []
    assert [i["id"] for i in authed.get("/api/items").json()["items"]] == [a]
    session.expire_all()
    assert session.get(Keyword, k).deleted_at is not None


def test_keywords_create_rules(authed, make_keyword):
    r = authed.post("/api/keywords", json={"text": 'cats "big dog"'})
    assert r.status_code == 201
    kid = r.json()["id"]
    assert authed.post("/api/keywords", json={"text": 'cats "big dog"'}).status_code == 409
    assert authed.post("/api/keywords", json={"text": "-dogs"}).status_code == 400
    assert authed.post("/api/keywords", json={"text": "  "}).status_code == 400
    authed.delete(f"/api/keywords/{kid}")
    r = authed.post("/api/keywords", json={"text": 'cats "big dog"'})
    assert r.status_code == 201 and r.json()["id"] == kid
    assert len(authed.get("/api/keywords").json()) == 1


def test_settings_masked_value_ignored_on_patch(authed):
    assert authed.patch("/api/settings", json={"youtube.api_key": "SECRET"}).status_code == 200
    s = authed.get("/api/settings").json()
    assert s["youtube.api_key"] == "••••"
    assert "auth.password_hash" not in s
    r = authed.patch("/api/settings", json={"youtube.api_key": "••••", "feed.retention_days": 7})
    assert r.status_code == 200
    from app.settings_store import get
    from sqlalchemy.orm import Session
    with Session(authed.app.state.engine) as s2:
        assert get(s2, "youtube.api_key") == "SECRET"
        assert get(s2, "feed.retention_days") == 7
    assert authed.patch("/api/settings", json={"nope": 1}).status_code == 400
    assert authed.patch("/api/settings", json={"feed.retention_days": "x"}).status_code == 400


def test_sources_status_and_quota(authed, make_item, make_keyword, session):
    make_keyword("a")
    make_keyword("b")
    make_item(source="reddit")
    make_item(source="reddit", seen=True)
    make_item(source="reddit", hidden=True)
    session.add(SourceState(source="reddit", consecutive_failures=3, last_error="bad",
                            last_success_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
    session.commit()
    authed.patch("/api/settings", json={"source_enabled.tiktok": False})
    body = authed.get("/api/sources").json()
    by = {s["name"]: s for s in body["sources"]}
    assert set(by) == {"youtube", "reddit", "bluesky", "tiktok", "x"}
    assert by["reddit"]["status"] == "red"
    assert by["reddit"]["last_error"] == "bad"
    assert by["reddit"]["unread_count"] == 1
    assert by["reddit"]["interval_min"] == 5
    assert by["reddit"]["enabled"] is True
    assert by["tiktok"]["status"] == "off" and by["tiktok"]["enabled"] is False
    assert by["bluesky"]["status"] == "green"
    assert body["youtube_quota"] == {"projected": 2 * 48 * 101, "limit": 10000}


def test_media_path_traversal_403(authed, make_item):
    a = make_item(media_type="video", archive_status="done", archive_path="/etc/passwd")
    assert authed.get(f"/media/{a}").status_code == 403


def test_media_serves_range_and_404(authed, make_item, archive_dir):
    f = archive_dir / "v.mp4"
    f.write_bytes(b"0123456789abcdef")
    a = make_item(media_type="video", archive_status="done", archive_path=str(f))
    r = authed.get(f"/media/{a}", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert r.content == b"0123456789"
    b = make_item(media_type="video", archive_status="queued", archive_path=str(f))
    assert authed.get(f"/media/{b}").status_code == 404
    c = make_item(media_type="video", archive_status="done", archive_path=str(archive_dir / "gone.mp4"))
    assert authed.get(f"/media/{c}").status_code == 404


def test_media_requires_auth(client, make_item):
    assert client.get("/media/1").status_code == 401


def test_api_unknown_route_is_json_404(authed):
    r = authed.get("/api/nope")
    assert r.status_code == 404
    assert r.json()


def test_x_accounts(authed, monkeypatch, tmp_path):
    from app.sources import x_accounts
    calls = {}

    async def fake_list(path):
        calls["path"] = path
        return [{"username": "bob", "active": True, "last_used": None}]

    async def fake_add(path, username, cookies):
        if "auth_token" not in cookies:
            raise ValueError("missing auth_token")
        calls["add"] = (username, cookies)

    async def fake_remove(path, username):
        calls["rm"] = username

    monkeypatch.setattr(x_accounts, "list", fake_list)
    monkeypatch.setattr(x_accounts, "add", fake_add)
    monkeypatch.setattr(x_accounts, "remove", fake_remove)
    assert authed.get("/api/x/accounts").json() == [{"username": "bob", "active": True, "last_used": None}]
    assert calls["path"] == tmp_path / "data" / "x_accounts.db"
    r = authed.post("/api/x/accounts", json={"username": "bob", "cookies": "auth_token=a; ct0=b"})
    assert r.status_code == 201 and "cookies" not in r.text
    assert authed.post("/api/x/accounts", json={"username": "bob", "cookies": "zzz"}).status_code == 400
    assert authed.delete("/api/x/accounts/bob").status_code == 204
    assert calls["rm"] == "bob"


def test_startup_creates_db(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app

    cfg = Settings(data_dir=tmp_path / "d", archive_dir=tmp_path / "a", app_password="pw-secret-1", secret_key="k" * 32)
    app = create_app(settings=cfg)
    app.dependency_overrides[__import__("app.api", fromlist=["x"]).get_settings] = lambda: cfg
    with TestClient(app) as c:
        assert c.post("/api/login", json={"password": "pw-secret-1"}).status_code == 204
        assert c.get("/api/items").json() == {"items": [], "next_cursor": None}
    assert (tmp_path / "d" / "app.db").exists()
    app.state.engine.dispose()


def test_patch_settings_rejects_password_hash(authed, client):
    assert authed.patch("/api/settings", json={"auth.password_hash": "x"}).status_code == 400
    client.cookies.clear()
    assert client.post("/api/login", json={"password": "pw-secret-1"}).status_code == 204


def test_settings_requires_strong_secrets(tmp_path):
    import pytest
    from pydantic import ValidationError
    from app.config import Settings

    with pytest.raises(ValidationError):
        Settings(app_password="", secret_key="k" * 32)
    with pytest.raises(ValidationError):
        Settings(app_password="pw-secret-1", secret_key="short")


def test_password_change_revokes_other_sessions(authed, app):
    from fastapi.testclient import TestClient

    other = TestClient(app)
    other.post("/api/login", json={"password": "pw-secret-1"})
    assert other.get("/api/items").status_code == 200
    assert authed.put("/api/password", json={"current": "pw-secret-1", "new": "newpassword1"}).status_code == 204
    assert authed.get("/api/items").status_code == 200  # fresh cookie
    assert other.get("/api/items").status_code == 401


def test_x_account_empty_username_400(authed):
    assert authed.post("/api/x/accounts", json={"username": "  ", "cookies": "auth_token=a; ct0=b"}).status_code == 400


def test_settings_change_reschedules_that_source_now(authed, session):
    from datetime import datetime, timedelta, timezone
    from app.models import SourceState

    later = datetime.now(timezone.utc) + timedelta(hours=4)
    for name in ("tiktok", "reddit"):
        session.add(SourceState(source=name, consecutive_failures=5, needs_setup=False,
                                using_fallback=False, next_run_at=later))
    session.commit()
    assert authed.patch("/api/settings", json={"tiktok.cookies": "sessionid=a"}).status_code == 200
    session.expire_all()
    assert session.get(SourceState, "tiktok").next_run_at is None
    assert session.get(SourceState, "reddit").next_run_at is not None  # untouched source keeps its backoff


def test_delete_archive_removes_file_and_resets_item(authed, make_item, archive_dir):
    f = archive_dir / "v.mp4"
    f.write_bytes(b"x")
    i = make_item(media_type="video", archive_status="done", archive_path=str(f))
    assert authed.delete(f"/api/items/{i}/archive").status_code == 204
    assert not f.exists()
    assert authed.get(f"/media/{i}").status_code == 404
    assert authed.delete(f"/api/items/{i}/archive").status_code == 409  # no longer archived
    outside = make_item(media_type="video", archive_status="done", archive_path="/etc/passwd")
    assert authed.delete(f"/api/items/{outside}/archive").status_code == 403


import pytest as _pytest


@_pytest.mark.parametrize("sort", ["newest", "oldest", "duration"])
def test_items_pagination_follows_sort(authed, make_item, sort):
    ids = [make_item(duration_s=d) for d in (30, None, 90, 30, 10)]
    seen, cursor = [], None
    for _ in range(10):
        url = f"/api/items?sort={sort}&limit=2" + (f"&cursor={cursor}" if cursor else "")
        body = authed.get(url).json()
        seen += [i["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == sorted(ids) and len(seen) == len(ids)  # each item exactly once
    if sort == "oldest":
        assert seen == ids
    elif sort == "newest":
        assert seen == ids[::-1]
    else:  # longest first, missing durations last, ties newest first
        assert seen == [ids[2], ids[3], ids[0], ids[4], ids[1]]
