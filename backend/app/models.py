from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SOURCES = ("youtube", "reddit", "bluesky", "tiktok", "x")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class _UTC(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


class Keyword(Base):
    __tablename__ = "keywords"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(_UTC, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("source", "source_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String)
    source_id: Mapped[str] = mapped_column(String)
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    found_at: Mapped[datetime] = mapped_column(_UTC, default=utcnow)
    media_type: Mapped[str] = mapped_column(String, default="text")  # video|image|text
    thumbnail_url: Mapped[str | None] = mapped_column(String, nullable=True)
    embed_url: Mapped[str | None] = mapped_column(String, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seen: Mapped[bool] = mapped_column(default=False)
    hidden: Mapped[bool] = mapped_column(default=False)
    from_backfill: Mapped[bool] = mapped_column(default=False)
    # none|queued|downloading|done|failed
    archive_status: Mapped[str] = mapped_column(String, default="none")
    archive_path: Mapped[str | None] = mapped_column(String, nullable=True)
    archive_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)


class ItemKeyword(Base):
    __tablename__ = "item_keywords"

    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.id", ondelete="CASCADE"), primary_key=True)


class KeywordCursor(Base):
    __tablename__ = "keyword_cursors"

    source: Mapped[str] = mapped_column(String, primary_key=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keywords.id", ondelete="CASCADE"), primary_key=True)
    since: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    first_cycle_done: Mapped[bool] = mapped_column(default=False)


class SourceState(Base):
    __tablename__ = "source_state"

    source: Mapped[str] = mapped_column(String, primary_key=True)
    last_run_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    last_new_item_at: Mapped[datetime | None] = mapped_column(_UTC, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    needs_setup: Mapped[bool] = mapped_column(default=False)
    using_fallback: Mapped[bool] = mapped_column(default=False)


class SourceTest(Base):
    """A one-off live search requested from the UI and run by the worker."""

    __tablename__ = "source_tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String)
    query: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="pending")  # pending|running|done
    ok: Mapped[bool | None] = mapped_column(nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(_UTC, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value_json: Mapped[str] = mapped_column(Text)
