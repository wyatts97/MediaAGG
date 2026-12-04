"""Play a not-yet-archived video in the web UI by fetching it on demand with yt-dlp.

TikTok's own video URLs are signed, short-lived and refuse other sites, and its
embeds push a login, so the server downloads the file once into a short-lived
cache and serves it like an archived video (with range support).
"""
import logging
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session
from yt_dlp import YoutubeDL

from app.api import get_session, get_settings
from app.api.auth import require_auth
from app.config import Settings
from app.models import Item

log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_auth)])

STREAM_SOURCES = {"tiktok"}
CACHE_TTL_S = 24 * 3600
MAX_FILESIZE = 300 * 1024**2
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(item_id: int) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(item_id, threading.Lock())


def _prune(cache: Path) -> None:
    cutoff = time.time() - CACHE_TTL_S
    for f in cache.glob("*"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def fetch(url: str, dest_stem: Path, cookies: Path | None) -> Path:
    """Download one progressive (single-file) video; the web image has no ffmpeg to merge."""
    opts = {
        "format": "b[ext=mp4][vcodec!=none][acodec!=none]/b[vcodec!=none][acodec!=none]/b",
        "outtmpl": f"{dest_stem}.%(ext)s",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "max_filesize": MAX_FILESIZE,
    }
    if cookies is not None and cookies.is_file():
        opts["cookiefile"] = str(cookies)
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        downloads = info.get("requested_downloads") or []
        if downloads and downloads[0].get("filepath"):
            return Path(downloads[0]["filepath"])
        return Path(ydl.prepare_filename(info))


@router.get("/items/{item_id}/stream")
def stream_item(
    item_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    item = session.get(Item, item_id)
    if item is None or item.media_type != "video" or not item.url:
        raise HTTPException(status_code=404, detail="Not found")
    if item.archive_status == "done" and item.archive_path:
        return RedirectResponse(f"/media/{item.id}", status_code=307)
    if item.source not in STREAM_SOURCES:
        raise HTTPException(status_code=404, detail="Not playable from the server")

    cache = settings.data_dir / "stream-cache"
    cache.mkdir(parents=True, exist_ok=True)
    stem = cache / str(item.id)
    with _lock_for(item.id):  # the <video> tag fires several range requests at once
        found = [p for p in cache.glob(f"{item.id}.*") if not p.name.endswith(".part")]
        if found:
            found[0].touch()
            return FileResponse(found[0], media_type="video/mp4")
        _prune(cache)
        try:
            path = fetch(item.url, stem, settings.data_dir / "cookies" / f"{item.source}.txt")
        except Exception as err:  # noqa: BLE001 - report any yt-dlp failure as 502
            log.warning("stream fetch of %s failed: %s", item.url, err)
            raise HTTPException(status_code=502, detail="Could not fetch the video")
        if not path.is_file():
            raise HTTPException(status_code=502, detail="Could not fetch the video")
    return FileResponse(path, media_type="video/mp4")
