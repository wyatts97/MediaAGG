import pytest

from app import settings_store as ss


def test_defaults(session):
    assert ss.get(session, "archive.enabled") is False
    assert ss.get(session, "poll_interval_min.youtube") == 30


def test_set_roundtrip(session):
    ss.set(session, "archive.max_height", 720)
    ss.set(session, "archive.when_full", "delete_oldest")
    session.commit()
    assert ss.get(session, "archive.max_height") == 720
    assert ss.get(session, "archive.when_full") == "delete_oldest"


def test_set_updates_existing_row(session):
    ss.set(session, "feed.retention_days", 10)
    ss.set(session, "feed.retention_days", 20)
    assert ss.get(session, "feed.retention_days") == 20


def test_unknown_key_rejected(session):
    with pytest.raises(KeyError):
        ss.set(session, "nope", 1)
    with pytest.raises(KeyError):
        ss.get(session, "nope")


def test_bad_when_full_rejected(session):
    with pytest.raises(ValueError):
        ss.set(session, "archive.when_full", "explode")


def test_type_mismatch_rejected(session):
    with pytest.raises(TypeError):
        ss.set(session, "archive.max_height", "720")
    with pytest.raises(TypeError):
        ss.set(session, "archive.max_height", True)
    with pytest.raises(TypeError):
        ss.set(session, "archive.enabled", 1)


def test_dict_default_is_copy(session):
    d = ss.get(session, "archive.sources")
    d["reddit"] = True
    assert ss.DEFAULTS["archive.sources"]["reddit"] is False
    assert ss.get(session, "archive.sources")["reddit"] is False


def test_set_does_not_commit(session, engine):
    from sqlalchemy.orm import Session

    ss.set(session, "feed.hide_seen", True)
    with Session(engine) as other:
        assert ss.get(other, "feed.hide_seen") is False


def test_secrets_masked(session):
    ss.set(session, "youtube.api_key", "xyz")
    pub = ss.all_public(session)
    assert pub["youtube.api_key"] == "••••"
    assert pub["reddit.client_secret"] == ""
    assert "auth.password_hash" not in pub
