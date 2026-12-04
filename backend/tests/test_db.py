import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models import Item


def test_wal_and_busy_timeout(engine):
    with engine.connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert c.execute(text("PRAGMA busy_timeout")).scalar() == 5000


def test_item_unique_source_id(session):
    session.add(Item(source="youtube", source_id="abc"))
    session.commit()
    session.add(Item(source="youtube", source_id="abc"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_fts_indexes_items(session):
    item = Item(source="youtube", source_id="s1", title="Starship flight 12")
    session.add(item)
    session.commit()
    rows = session.execute(
        text("SELECT rowid FROM items_fts WHERE items_fts MATCH 'starship'")
    ).scalars().all()
    assert rows == [item.id]


def test_concurrent_writers(engine):
    errors = []

    def writer(prefix):
        try:
            with Session(engine) as s:
                for i in range(50):
                    s.add(Item(source="reddit", source_id=f"{prefix}-{i}"))
                    s.commit()
        except OperationalError as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(p,)) for p in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    with Session(engine) as s:
        assert s.query(Item).count() == 100
