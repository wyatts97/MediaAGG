from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app import settings_store
from app.models import Item, Keyword, KeywordCursor, SourceState
from app.sources.base import RawItem
from app.worker.scheduler import run_cycle

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


class FakeSource:
    def __init__(self, name, results=None, error=None, fallback=False):
        self.name = name
        self.results = results or {}
        self.error = error
        self.using_fallback = fallback
        self.calls: list[tuple[str, datetime | None]] = []

    async def search(self, query, since):
        self.calls.append((query, since))
        if self.error:
            raise self.error
        return self.results.get(query, [])


def raw(id, title, minutes=0):
    return RawItem(
        source_id=id,
        url=f"https://example.com/{id}",
        title=title,
        author="a",
        published_at=NOW - timedelta(days=1) + timedelta(minutes=minutes),
        media_type="video",
    )


@pytest.fixture
def factory(engine):
    return sessionmaker(engine, expire_on_commit=False)


def add_keywords(factory, *texts):
    with factory() as s:
        for t in texts:
            s.add(Keyword(text=t))
        s.commit()


def state(factory, name):
    with factory() as s:
        return s.get(SourceState, name)


async def test_one_source_failure_isolated(factory):
    add_keywords(factory, "cats")
    yt = FakeSource("youtube", error=RuntimeError("boom"))
    rd = FakeSource("reddit", {"cats": [raw("r1", "cats rule")]})
    await run_cycle(factory, {"youtube": yt, "reddit": rd}, NOW)
    with factory() as s:
        assert [i.source_id for i in s.scalars(select(Item))] == ["r1"]
    assert state(factory, "youtube").consecutive_failures == 1
    assert "boom" in state(factory, "youtube").last_error
    assert state(factory, "reddit").consecutive_failures == 0
    assert state(factory, "reddit").last_success_at is not None


async def test_not_due_skipped(factory):
    add_keywords(factory, "cats")
    with factory() as s:
        s.add(SourceState(source="reddit", next_run_at=NOW + timedelta(minutes=1)))
        s.commit()
    rd = FakeSource("reddit")
    await run_cycle(factory, {"reddit": rd}, NOW)
    assert rd.calls == []


async def test_due_runs_and_schedules_next(factory):
    add_keywords(factory, "cats")
    rd = FakeSource("reddit")
    await run_cycle(factory, {"reddit": rd}, NOW)
    st = state(factory, "reddit")
    assert len(rd.calls) == 1
    assert st.last_run_at == NOW
    assert st.next_run_at == NOW + timedelta(minutes=5)


async def test_disabled_skipped(factory):
    add_keywords(factory, "cats")
    with factory() as s:
        settings_store.set(s, "source_enabled.reddit", False)
        s.commit()
    rd = FakeSource("reddit")
    await run_cycle(factory, {"reddit": rd}, NOW)
    assert rd.calls == []


async def test_keywords_searched_sequentially_with_cursor_since(factory):
    add_keywords(factory, "cats", "dogs", "-only")
    since = NOW - timedelta(hours=3)
    with factory() as s:
        cats = s.scalar(select(Keyword).where(Keyword.text == "cats"))
        s.add(KeywordCursor(source="reddit", keyword_id=cats.id, since=since))
        s.commit()
    rd = FakeSource("reddit")
    await run_cycle(factory, {"reddit": rd}, NOW)
    by_query = dict(rd.calls)
    assert [q for q, _ in rd.calls] == ["cats", "dogs"]  # empty query skipped
    assert by_query["cats"] == since
    assert by_query["dogs"] is None


async def test_failure_stops_remaining_keywords(factory):
    add_keywords(factory, "cats", "dogs")
    rd = FakeSource("reddit", error=RuntimeError("x"))
    await run_cycle(factory, {"reddit": rd}, NOW)
    assert len(rd.calls) == 1
    assert state(factory, "reddit").next_run_at == NOW + timedelta(minutes=5)


async def test_fallback_flag_persisted(factory):
    add_keywords(factory, "cats")
    tt = FakeSource("tiktok", fallback=True)
    await run_cycle(factory, {"tiktok": tt}, NOW)
    st = state(factory, "tiktok")
    assert st.using_fallback is True
    assert NOW + timedelta(minutes=12) <= st.next_run_at <= NOW + timedelta(minutes=18)
