"""Archive disk usage and the storage cap."""
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import settings_store
from app.models import Item

log = logging.getLogger(__name__)


def used_bytes(archive_dir: Path) -> int:
    total = 0
    for p in Path(archive_dir).rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def make_room(session: Session, archive_dir: Path, cap_bytes: int, needed_bytes: int = 0) -> bool:
    """True if there is room under the cap, deleting oldest archives if configured to."""
    if used_bytes(archive_dir) + needed_bytes < cap_bytes:
        return True
    if settings_store.get(session, "archive.when_full") != "delete_oldest":
        return False
    oldest = session.scalars(
        select(Item)
        .where(Item.archive_status == "done")
        .order_by(Item.archived_at.asc(), Item.id.asc())
    ).all()
    for item in oldest:
        if item.archive_path:
            try:
                Path(item.archive_path).unlink(missing_ok=True)
            except OSError as err:
                log.warning("could not delete %s: %s", item.archive_path, err)
                continue
        item.archive_status = "none"
        item.archive_path = None
        item.archived_at = None
        session.commit()
        if used_bytes(archive_dir) + needed_bytes < cap_bytes:
            return True
    return used_bytes(archive_dir) + needed_bytes < cap_bytes
