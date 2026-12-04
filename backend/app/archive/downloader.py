"""Download queued videos with yt-dlp under the storage cap."""
import asyncio
import logging
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from yt_dlp import YoutubeDL

from app import settings_store
from app.archive.storage import make_room
from app.models import Item, utcnow

log = logging.getLogger(__name__)

COOKIES_DIR = Path("/data/cookies")
BATCH = 2
WARN_INTERVAL_S = 3600
_last_cap_warning = float("-inf")


def download(item: Item, archive_dir: Path, max_height: int) -> Path:
    opts = {
        "format": f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(archive_dir / item.source / "%(upload_date)s - %(title).80B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    cookies = COOKIES_DIR / f"{item.source}.txt"
    if cookies.exists():
        opts["cookiefile"] = str(cookies)
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(item.url, download=True)
        downloads = info.get("requested_downloads") or []
        if downloads and downloads[0].get("filepath"):
            return Path(downloads[0]["filepath"])
        return Path(ydl.prepare_filename(info)).with_suffix(".mp4")


def reset_stuck(session: Session) -> int:
    """Items left `downloading` by a crashed worker go back to the queue."""
    rows = session.scalars(select(Item).where(Item.archive_status == "downloading")).all()
    for item in rows:
        item.archive_status = "queued"
    session.commit()
    return len(rows)


async def process_queue(
    session_factory: sessionmaker, archive_dir: Path, *, download=download
) -> None:
    with session_factory() as session:
        items = session.scalars(
            select(Item)
            .where(Item.archive_status == "queued")
            .order_by(Item.found_at.asc(), Item.id.asc())
            .limit(BATCH)
        ).all()
        for item in items:
            cap_bytes = settings_store.get(session, "archive.cap_gb") * 1024**3
            if not make_room(session, archive_dir, cap_bytes):
                global _last_cap_warning
                if time.monotonic() - _last_cap_warning >= WARN_INTERVAL_S:
                    log.warning("archive cap reached; leaving items queued")
                    _last_cap_warning = time.monotonic()
                return
            max_height = settings_store.get(session, "archive.max_height")
            item.archive_status = "downloading"
            session.commit()
            try:
                path = await asyncio.to_thread(download, item, archive_dir, max_height)
                item.archive_status = "done"
                item.archive_path = str(Path(path).absolute())
                item.archived_at = utcnow()
                item.archive_error = None
            except Exception as err:  # noqa: BLE001 - any failure marks the item failed
                log.warning("archive of %s failed: %s", item.url, err)
                item.archive_status = "failed"
                item.archive_error = str(err)
            session.commit()
