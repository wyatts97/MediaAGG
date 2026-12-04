from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass
class RawItem:
    source_id: str
    url: str
    title: str
    author: str
    published_at: datetime
    media_type: str
    thumbnail_url: str | None = None
    embed_url: str | None = None
    width: int | None = None
    height: int | None = None
    duration_s: int | None = None


class SourceError(Exception):
    pass


class NeedsSetup(SourceError):
    """Credentials are missing."""


class Source(Protocol):
    name: str
    using_fallback: bool

    async def search(self, query: str, since: datetime | None) -> list[RawItem]: ...
