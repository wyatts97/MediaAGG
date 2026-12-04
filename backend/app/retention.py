"""Purge old feed items; archived items are kept while their file exists."""
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import settings_store
from app.models import Item


def purge(session: Session, now: datetime) -> int:
    """Delete expired non-archived items and `done` items whose file is gone. Does not commit."""
    cutoff = now - timedelta(days=settings_store.get(session, "feed.retention_days"))
    ids = set(
        session.scalars(
            select(Item.id).where(Item.found_at < cutoff, Item.archive_status != "done")
        )
    )
    for item in session.scalars(select(Item).where(Item.archive_status == "done")):
        if not item.archive_path or not Path(item.archive_path).exists():
            ids.add(item.id)
    if ids:
        session.execute(delete(Item).where(Item.id.in_(ids)))
        session.expire_all()
    return len(ids)
