from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import settings_store
from app.matching import matches, parse_rule
from app.models import Item, ItemKeyword, Keyword, KeywordCursor, SourceState, utcnow
from app.sources.base import RawItem


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def active_keywords(session: Session) -> list[Keyword]:
    return list(session.scalars(select(Keyword).where(Keyword.deleted_at.is_(None))))


def ingest(session: Session, source: str, keyword: Keyword, raw: list[RawItem]) -> list[Item]:
    """Store new matching items for one (source, keyword). Flushes, never commits."""
    cursor = session.get(KeywordCursor, (source, keyword.id))
    if cursor is None:
        cursor = KeywordCursor(source=source, keyword_id=keyword.id, first_cycle_done=False)
        session.add(cursor)
    state = session.get(SourceState, source)
    if state is None:
        state = SourceState(source=source)
        session.add(state)

    backfill = not cursor.first_cycle_done
    archive = (
        settings_store.get(session, "archive.enabled")
        and settings_store.get(session, "archive.sources").get(source, False)
        and not backfill
    )
    rule = parse_rule(keyword.text)
    new_items: list[Item] = []

    for r in raw:
        if not matches(rule, r.title or ""):
            continue
        item = session.scalar(
            select(Item).where(Item.source == source, Item.source_id == r.source_id)
        )
        if item is None:
            item = Item(
                source=source,
                source_id=r.source_id,
                url=r.url,
                title=r.title or "",
                author=r.author,
                published_at=r.published_at,
                media_type=r.media_type,
                thumbnail_url=r.thumbnail_url,
                embed_url=r.embed_url,
                width=r.width,
                height=r.height,
                duration_s=r.duration_s,
                from_backfill=backfill,
                archive_status="queued" if archive and r.media_type == "video" else "none",
            )
            session.add(item)
            session.flush()
            new_items.append(item)
        if session.get(ItemKeyword, (item.id, keyword.id)) is None:
            session.add(ItemKeyword(item_id=item.id, keyword_id=keyword.id))
            session.flush()

    seen = [_aware(r.published_at) for r in raw if r.published_at is not None]
    if seen:
        newest = max(seen)
        cursor.since = newest if cursor.since is None else max(cursor.since, newest)
    cursor.first_cycle_done = True
    if new_items:
        state.last_new_item_at = utcnow()
    session.flush()
    return new_items
