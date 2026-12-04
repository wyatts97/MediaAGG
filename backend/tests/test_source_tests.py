import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker

from app.models import SourceState, SourceTest
from app.worker import source_tests


class _Ok:
    using_fallback = False

    async def search(self, query, since):
        return []


async def test_passing_test_clears_backoff(engine, monkeypatch):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        s.add(SourceState(source="tiktok", consecutive_failures=5, needs_setup=False,
                          using_fallback=False,
                          next_run_at=datetime.now(timezone.utc) + timedelta(hours=4)))
        s.add(SourceTest(source="tiktok", query="cats"))
        s.commit()
    monkeypatch.setattr(source_tests, "build_sources", lambda *a: {"tiktok": _Ok()})
    task = asyncio.create_task(source_tests.run_forever(factory, None, None))
    for _ in range(50):
        await asyncio.sleep(0.05)
        with factory() as s:
            if s.get(SourceTest, 1).status == "done":
                break
    task.cancel()
    with factory() as s:
        assert s.get(SourceTest, 1).ok is True
        assert s.get(SourceState, "tiktok").next_run_at is None
