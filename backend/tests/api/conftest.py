from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import get_session, get_settings
from app.config import Settings
from app.main import create_app
from app.models import Item, ItemKeyword, Keyword


@pytest.fixture
def archive_dir(tmp_path):
    d = tmp_path / "archive"
    d.mkdir()
    return d


@pytest.fixture
def app(engine, tmp_path, archive_dir):
    settings = Settings(
        data_dir=tmp_path / "data",
        archive_dir=archive_dir,
        app_password="pw-secret-1",
        secret_key="k" * 32,
    )
    app = create_app(settings=settings, engine=engine)

    def _session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_settings] = lambda: settings
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def authed(client):
    r = client.post("/api/login", json={"password": "pw-secret-1"})
    assert r.status_code == 204
    return client


@pytest.fixture
def make_item(session):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    counter = {"n": 0}

    def _make(**kw):
        counter["n"] += 1
        n = counter["n"]
        fields = dict(
            source="reddit",
            source_id=f"id{n}",
            title=f"title {n}",
            author="auth",
            found_at=base + timedelta(minutes=n),
        )
        kw_ids = kw.pop("keyword_ids", [])
        fields.update(kw)
        item = Item(**fields)
        session.add(item)
        session.flush()
        for k in kw_ids:
            session.add(ItemKeyword(item_id=item.id, keyword_id=k))
        session.commit()
        return item.id

    return _make


@pytest.fixture
def make_keyword(session):
    def _make(text):
        k = Keyword(text=text)
        session.add(k)
        session.commit()
        return k.id

    return _make
