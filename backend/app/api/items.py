import base64
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from pathlib import Path

from app.api import get_session, get_settings
from app.api.auth import require_auth
from app.config import Settings
from app.models import Item, ItemKeyword, Keyword

router = APIRouter(dependencies=[Depends(require_auth)])


class KeywordRef(BaseModel):
    id: int
    text: str


class ItemOut(BaseModel):
    id: int
    source: str
    source_id: str
    url: str | None
    title: str | None
    author: str | None
    published_at: datetime | None
    found_at: datetime
    media_type: str
    thumbnail_url: str | None
    embed_url: str | None
    width: int | None
    height: int | None
    duration_s: int | None
    seen: bool
    hidden: bool
    archive_status: str
    archive_error: str | None
    archived_at: datetime | None
    keywords: list[KeywordRef]
    media_url: str | None


class ItemsPage(BaseModel):
    items: list[ItemOut]
    next_cursor: str | None


def _encode_cursor(item: Item) -> str:
    raw = f"{item.found_at.isoformat()}|{item.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        ts, _, ident = raw.rpartition("|")
        return datetime.fromisoformat(ts), int(ident)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid cursor")


def _encode_offset(offset: int) -> str:
    return base64.urlsafe_b64encode(f"off|{offset}".encode()).decode()


def _decode_offset(cursor: str) -> int:
    try:
        tag, _, n = base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
        if tag != "off" or int(n) < 0:
            raise ValueError
        return int(n)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid cursor")


def _fts_query(q: str) -> str:
    return " ".join('"' + tok.replace('"', '""') + '"' for tok in q.split())


@router.get("/items", response_model=ItemsPage)
def list_items(
    source: str | None = None,
    keyword_id: int | None = None,
    q: str | None = None,
    unseen: bool = False,
    archived: bool = False,
    cursor: str | None = None,
    limit: int = Query(40, ge=1, le=100),
    sort: str = Query("newest", pattern="^(newest|oldest|duration|relevance)$"),
    session: Session = Depends(get_session),
):
    if archived:
        # The Archive page lists every saved file, including items hidden from the feed.
        stmt = select(Item).where(Item.archive_status == "done")
    else:
        stmt = select(Item).where(Item.hidden.is_(False))
    if source:
        stmt = stmt.where(Item.source == source)
    if keyword_id is not None:
        stmt = stmt.where(
            Item.id.in_(select(ItemKeyword.item_id).where(ItemKeyword.keyword_id == keyword_id))
        )
    if unseen:
        stmt = stmt.where(Item.seen.is_(False))
    if q and q.strip():
        stmt = stmt.where(
            Item.id.in_(
                select(text("rowid")).select_from(text("items_fts")).where(
                    text("items_fts MATCH :fq").bindparams(fq=_fts_query(q))
                )
            )
        )
    # The cursor must follow the sort order: keyset on (found_at, id) in the sort's
    # direction for the time sorts, a plain offset for duration (not unique or monotonic).
    offset = 0
    if cursor:
        if sort == "duration":
            offset = _decode_offset(cursor)
        else:
            c_ts, c_id = _decode_cursor(cursor)
            if sort == "oldest":
                stmt = stmt.where(
                    or_(Item.found_at > c_ts, and_(Item.found_at == c_ts, Item.id > c_id))
                )
            else:
                stmt = stmt.where(
                    or_(Item.found_at < c_ts, and_(Item.found_at == c_ts, Item.id < c_id))
                )

    # Apply sorting
    if sort == "oldest":
        order = [Item.found_at.asc(), Item.id.asc()]
    elif sort == "duration":
        order = [Item.duration_s.desc().nullslast(), Item.found_at.desc(), Item.id.desc()]
    elif sort == "relevance":
        # For relevance, we'd need FTS rank; fallback to newest for now
        order = [Item.found_at.desc(), Item.id.desc()]
    else:  # newest (default)
        order = [Item.found_at.desc(), Item.id.desc()]

    rows = list(session.scalars(stmt.order_by(*order).offset(offset).limit(limit + 1)))
    page = rows[:limit]
    kw_by_item: dict[int, list[KeywordRef]] = {i.id: [] for i in page}
    if page:
        pairs = session.execute(
            select(ItemKeyword.item_id, Keyword.id, Keyword.text)
            .join(Keyword, Keyword.id == ItemKeyword.keyword_id)
            .where(ItemKeyword.item_id.in_(kw_by_item), Keyword.deleted_at.is_(None))
            .order_by(Keyword.id)
        )
        for item_id, kid, ktext in pairs:
            kw_by_item[item_id].append(KeywordRef(id=kid, text=ktext))
    items = [
        ItemOut(
            **{f: getattr(i, f) for f in ItemOut.model_fields if hasattr(i, f)},
            keywords=kw_by_item[i.id],
            media_url=f"/media/{i.id}" if i.archive_status == "done" else None,
        )
        for i in page
    ]
    next_cursor = None
    if len(rows) > limit:
        next_cursor = _encode_offset(offset + limit) if sort == "duration" else _encode_cursor(page[-1])
    return ItemsPage(items=items, next_cursor=next_cursor)


class ArchiveStatusOut(BaseModel):
    id: int
    archive_status: str
    archive_error: str | None
    media_url: str | None


@router.get("/items/archive-status", response_model=list[ArchiveStatusOut])
def archive_status(ids: str = Query(""), session: Session = Depends(get_session)):
    """Current archive state for a few items, so the UI can follow downloads."""
    try:
        wanted = [int(x) for x in ids.split(",") if x.strip()][:100]
    except ValueError:
        raise HTTPException(status_code=400, detail="ids must be comma-separated integers")
    if not wanted:
        return []
    rows = session.scalars(select(Item).where(Item.id.in_(wanted))).all()
    return [
        ArchiveStatusOut(
            id=i.id,
            archive_status=i.archive_status,
            archive_error=i.archive_error,
            media_url=f"/media/{i.id}" if i.archive_status == "done" else None,
        )
        for i in rows
    ]


def _get_item(session: Session, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


@router.post("/items/{item_id}/seen", status_code=204)
def mark_seen(item_id: int, session: Session = Depends(get_session)):
    _get_item(session, item_id).seen = True
    session.commit()


@router.post("/items/{item_id}/hide", status_code=204)
def hide(item_id: int, session: Session = Depends(get_session)):
    _get_item(session, item_id).hidden = True
    session.commit()


@router.post("/items/{item_id}/archive", status_code=204)
def archive_now(item_id: int, session: Session = Depends(get_session)):
    item = _get_item(session, item_id)
    if item.media_type != "video":
        raise HTTPException(status_code=409, detail="Only videos can be archived")
    if item.archive_status in ("downloading", "done"):
        return
    item.archive_status = "queued"
    item.archive_error = None
    session.commit()


@router.delete("/items/{item_id}/archive", status_code=204)
def delete_archive(
    item_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    """Delete the archived file and reset the item; it stays in the feed, unarchived."""
    item = _get_item(session, item_id)
    if item.archive_status != "done" or not item.archive_path:
        raise HTTPException(status_code=409, detail="Item is not archived")
    path = Path(item.archive_path).resolve()
    if not path.is_relative_to(settings.archive_dir.resolve()):
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        path.unlink(missing_ok=True)
    except OSError as err:
        raise HTTPException(status_code=500, detail=f"Could not delete file: {err.strerror}")
    item.archive_status = "none"
    item.archive_path = None
    item.archived_at = None
    item.archive_error = None
    session.commit()


class StatsOut(BaseModel):
    total_items: int
    archived_items: int
    archived_bytes: int
    by_source: dict[str, int]
    by_day: dict[str, int]  # UTC date "YYYY-MM-DD" -> items found, last 14 days


@router.get("/stats", response_model=StatsOut)
def stats(session: Session = Depends(get_session)):
    """Counts for the dashboard, computed in the database (the item list is paged)."""
    visible = Item.hidden.is_(False)
    total = session.scalar(select(func.count()).select_from(Item).where(visible)) or 0
    by_source = {
        src: n for src, n in session.execute(
            select(Item.source, func.count()).where(visible).group_by(Item.source)
        )
    }
    paths = session.scalars(select(Item.archive_path).where(Item.archive_status == "done")).all()
    size = 0
    for p in paths:
        try:
            size += Path(p).stat().st_size if p else 0
        except OSError:
            pass
    since = (datetime.now(timezone.utc) - timedelta(days=14)).replace(tzinfo=None)
    day = func.date(Item.found_at)
    by_day = {
        str(d): n for d, n in session.execute(
            select(day, func.count()).where(visible, Item.found_at >= since).group_by(day)
        ) if d
    }
    return StatsOut(
        total_items=total, archived_items=len(paths), archived_bytes=size,
        by_source=by_source, by_day=by_day,
    )