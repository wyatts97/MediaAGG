from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker
from yt_dlp.utils import DownloadError

from app import settings_store
from app.archive import downloader, storage
from app.models import Item

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def make_item(session, sid, status="queued", minutes=0, **kw):
    item = Item(
        source="youtube",
        source_id=sid,
        url=f"https://example.com/{sid}",
        media_type="video",
        found_at=NOW + timedelta(minutes=minutes),
        archive_status=status,
        **kw,
    )
    session.add(item)
    session.commit()
    return item


def factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


async def test_success_sets_done(engine, session, tmp_path):
    item = make_item(session, "a")
    calls = []

    def fake(it, archive_dir, max_height):
        calls.append(max_height)
        p = archive_dir / "youtube" / "a.mp4"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        return p

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    session.refresh(item)
    assert item.archive_status == "done"
    assert item.archive_path == str(tmp_path / "youtube" / "a.mp4")
    assert item.archived_at is not None
    assert calls == [1080]


async def test_download_error_sets_failed_not_retried(engine, session, tmp_path):
    item = make_item(session, "a")
    count = 0

    def fake(it, archive_dir, max_height):
        nonlocal count
        count += 1
        raise DownloadError("Private video")

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    session.refresh(item)
    assert item.archive_status == "failed"
    assert "Private video" in item.archive_error
    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    assert count == 1


async def test_unwritable_dir_fails_cleanly(engine, session, tmp_path):
    item = make_item(session, "a")

    def fake(it, archive_dir, max_height):
        raise PermissionError("read-only")

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    session.refresh(item)
    assert item.archive_status == "failed"
    assert "read-only" in item.archive_error


async def test_takes_two_oldest_first(engine, session, tmp_path):
    items = [make_item(session, s, minutes=m) for s, m in (("c", 3), ("a", 1), ("b", 2))]
    seen = []

    def fake(it, archive_dir, max_height):
        seen.append(it.source_id)
        return archive_dir / f"{it.source_id}.mp4"

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    assert sorted(seen) == ["a", "b"]
    session.refresh(items[0])
    assert items[0].archive_status == "queued"


def _fill(session, tmp_path, name, size, minutes):
    p = tmp_path / name
    p.write_bytes(b"x" * size)
    return make_item(
        session,
        name,
        status="done",
        archive_path=str(p),
        archived_at=NOW + timedelta(minutes=minutes),
    )


async def test_cap_stop_leaves_queued(engine, session, tmp_path):
    settings_store.set(session, "archive.cap_gb", 1)
    session.commit()
    big = tmp_path / "big.bin"
    with open(big, "wb") as f:
        f.truncate(1024**3)
    item = make_item(session, "q")
    calls = []

    def fake(it, archive_dir, max_height):
        calls.append(1)
        return archive_dir / "q.mp4"

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    session.refresh(item)
    assert item.archive_status == "queued"
    assert calls == []


async def test_cap_delete_oldest_frees_space(engine, session, tmp_path):
    settings_store.set(session, "archive.cap_gb", 1)
    settings_store.set(session, "archive.when_full", "delete_oldest")
    session.commit()
    old = _fill(session, tmp_path, "old", 1024**3, 1)
    new = _fill(session, tmp_path, "new", 10, 2)
    queued = make_item(session, "q")

    def fake(it, archive_dir, max_height):
        return archive_dir / "q.mp4"

    await downloader.process_queue(factory(engine), tmp_path, download=fake)
    for i in (old, new, queued):
        session.refresh(i)
    assert not (tmp_path / "old").exists()
    assert (tmp_path / "new").exists()
    assert old.archive_status == "none" and old.archive_path is None
    assert new.archive_status == "done"
    assert queued.archive_status == "done"


def test_make_room_tolerates_missing_file(session, tmp_path):
    settings_store.set(session, "archive.cap_gb", 1)
    settings_store.set(session, "archive.when_full", "delete_oldest")
    gone = make_item(
        session, "gone", status="done", archive_path=str(tmp_path / "nope"), archived_at=NOW
    )
    _fill(session, tmp_path, "big", 1024**3, 5)
    assert storage.make_room(session, tmp_path, 1024**3) is True
    session.refresh(gone)
    assert gone.archive_status == "none"


async def test_stuck_downloading_reset(engine, session):
    stuck = make_item(session, "s", status="downloading")
    failed = make_item(session, "f", status="failed")
    downloader.reset_stuck(session)
    session.refresh(stuck)
    session.refresh(failed)
    assert stuck.archive_status == "queued"
    assert failed.archive_status == "failed"
