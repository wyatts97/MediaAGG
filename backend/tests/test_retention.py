from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import retention
from app.models import Item, ItemKeyword, Keyword

NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)
OLD = NOW - timedelta(days=60)


def add(session, sid, found, status="none", path=None):
    item = Item(
        source="youtube", source_id=sid, found_at=found, archive_status=status, archive_path=path
    )
    session.add(item)
    session.flush()
    return item


def test_retention_keeps_archived(session, tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    add(session, "old-none", OLD)
    add(session, "old-failed", OLD, "failed")
    add(session, "old-done", OLD, "done", str(f))
    add(session, "fresh", NOW - timedelta(days=1))
    kw = Keyword(text="k")
    session.add(kw)
    session.flush()
    victim = session.scalar(select(Item).where(Item.source_id == "old-none"))
    session.add(ItemKeyword(item_id=victim.id, keyword_id=kw.id))
    session.commit()

    assert retention.purge(session, NOW) == 2
    session.commit()
    left = {i.source_id for i in session.scalars(select(Item))}
    assert left == {"old-done", "fresh"}
    assert session.scalars(select(ItemKeyword)).all() == []


def test_retention_drops_done_with_missing_file(session, tmp_path):
    add(session, "gone", NOW, "done", str(tmp_path / "missing.mp4"))
    add(session, "nopath", NOW, "done", None)
    session.commit()
    assert retention.purge(session, NOW) == 2
    session.commit()
    assert session.scalars(select(Item)).all() == []
