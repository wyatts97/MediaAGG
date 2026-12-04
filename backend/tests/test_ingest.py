from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import settings_store
from app.models import Item, ItemKeyword, Keyword, KeywordCursor, SourceState
from app.sources.base import RawItem
from app.worker.ingest import active_keywords, ingest

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def raw(id, title, media_type="video", minutes=0):
    return RawItem(
        source_id=id,
        url=f"https://example.com/{id}",
        title=title,
        author="a",
        published_at=T0 + timedelta(minutes=minutes),
        media_type=media_type,
    )


def kw(session, text):
    k = Keyword(text=text)
    session.add(k)
    session.flush()
    return k


def test_non_matching_dropped(session):
    k = kw(session, "cats")
    new = ingest(session, "reddit", k, [raw("1", "cats rule"), raw("2", "dogs rule")])
    assert [i.source_id for i in new] == ["1"]
    assert session.scalars(select(Item)).all() == new


def test_dedup_links_second_keyword(session):
    k1, k2 = kw(session, "cats"), kw(session, "rule")
    first = ingest(session, "reddit", k1, [raw("1", "cats rule")])
    second = ingest(session, "reddit", k2, [raw("1", "cats rule")])
    assert len(first) == 1 and second == []
    assert len(session.scalars(select(Item)).all()) == 1
    assert len(session.scalars(select(ItemKeyword)).all()) == 2
    # re-ingesting under the same keyword adds no duplicate link
    ingest(session, "reddit", k2, [raw("1", "cats rule")])
    assert len(session.scalars(select(ItemKeyword)).all()) == 2


def test_first_cycle_is_backfill_and_not_archived(session):
    settings_store.set(session, "archive.enabled", True)
    k = kw(session, "cats")
    a = ingest(session, "youtube", k, [raw("1", "cats")])[0]
    assert a.from_backfill is True and a.archive_status == "none"
    b = ingest(session, "youtube", k, [raw("2", "cats")])[0]
    assert b.from_backfill is False and b.archive_status == "queued"


def test_image_not_queued(session):
    settings_store.set(session, "archive.enabled", True)
    k = kw(session, "cats")
    ingest(session, "youtube", k, [])
    i = ingest(session, "youtube", k, [raw("1", "cats", media_type="image")])[0]
    assert i.from_backfill is False and i.archive_status == "none"


def test_source_toggle_respected(session):
    settings_store.set(session, "archive.enabled", True)
    settings_store.set(
        session, "archive.sources",
        {"youtube": True, "tiktok": True, "x": True, "reddit": False, "bluesky": False},
    )
    k = kw(session, "cats")
    ingest(session, "reddit", k, [])
    i = ingest(session, "reddit", k, [raw("1", "cats")])[0]
    assert i.archive_status == "none"


def test_cursor_since_advances(session):
    k = kw(session, "cats")
    ingest(session, "reddit", k, [raw("1", "cats", minutes=5), raw("2", "dogs", minutes=9)])
    cur = session.get(KeywordCursor, ("reddit", k.id))
    assert cur.since == T0 + timedelta(minutes=9)
    assert cur.first_cycle_done is True
    ingest(session, "reddit", k, [])
    assert session.get(KeywordCursor, ("reddit", k.id)).since == T0 + timedelta(minutes=9)
    assert session.get(SourceState, "reddit").last_new_item_at is not None


def test_empty_title_skipped(session):
    k = kw(session, "cats")
    assert ingest(session, "reddit", k, [raw("1", ""), raw("2", None)]) == []
    assert session.scalars(select(Item)).all() == []


def test_deleted_keyword_excluded_from_active(session):
    a = kw(session, "cats")
    b = kw(session, "dogs")
    b.deleted_at = T0
    session.flush()
    assert active_keywords(session) == [a]


def test_cursor_since_never_moves_backward(session):
    k = kw(session, "cats")
    ingest(session, "reddit", k, [raw("1", "cats", minutes=9)])
    ingest(session, "reddit", k, [raw("2", "cats", minutes=3)])
    assert session.get(KeywordCursor, ("reddit", k.id)).since == T0 + timedelta(minutes=9)


def test_missing_published_at_does_not_crash(session):
    k = kw(session, "cats")
    bad = raw("1", "cats")
    bad.published_at = None
    naive = raw("2", "cats", minutes=4)
    naive.published_at = naive.published_at.replace(tzinfo=None)
    new = ingest(session, "reddit", k, [bad, naive])
    assert len(new) == 2
    assert session.get(KeywordCursor, ("reddit", k.id)).since == T0 + timedelta(minutes=4)
    only_bad = raw("3", "cats")
    only_bad.published_at = None
    ingest(session, "reddit", k, [only_bad])
    assert session.get(KeywordCursor, ("reddit", k.id)).since == T0 + timedelta(minutes=4)
