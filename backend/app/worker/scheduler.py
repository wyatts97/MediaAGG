"""Worker loop: poll each due source, search every active keyword, ingest, record health."""
import asyncio
import logging
import time
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app import retention, settings_store
from app.archive import downloader
from app.config import Settings
from app.db import SessionLocal, init_db, make_engine
from app.matching import parse_rule, search_query
from app.models import KeywordCursor, SourceState
from app.sources.base import Source
from app.sources.registry import build_sources
from app.worker import health, source_tests
from app.worker.ingest import active_keywords, ingest

log = logging.getLogger(__name__)

LOOP_SLEEP_S = 15
JITTER_SOURCES = {"tiktok", "x"}
PURGE_INTERVAL_S = 3600


def _get_state(session: Session, name: str) -> SourceState:
    state = session.get(SourceState, name)
    if state is None:
        state = SourceState(
            source=name, consecutive_failures=0, needs_setup=False, using_fallback=False
        )
        session.add(state)
        session.flush()
    return state


async def _run_source(session: Session, name: str, source: Source, now: datetime) -> None:
    keywords = active_keywords(session)
    try:
        for kw in keywords:
            query = search_query(parse_rule(kw.text))
            if not query:
                continue
            cursor = session.get(KeywordCursor, (name, kw.id))
            raw = await source.search(query, cursor.since if cursor else None)
            ingest(session, name, kw, raw)
        health.record_success(session, name, now)
    except Exception as err:  # noqa: BLE001 - one source must never stop the others
        log.warning("source %s failed: %s", name, err)
        session.rollback()
        health.record_failure(session, name, err, now)
    state = _get_state(session, name)
    state.last_run_at = now
    state.using_fallback = bool(getattr(source, "using_fallback", False))
    interval = settings_store.get(session, f"poll_interval_min.{name}")
    state.next_run_at = health.next_run(
        interval, state.consecutive_failures or 0, now, jitter=name in JITTER_SOURCES
    )
    session.commit()


async def run_cycle(
    session_factory: sessionmaker, sources: dict[str, Source], now: datetime
) -> None:
    for name, source in sources.items():
        try:
            with session_factory() as session:
                if not settings_store.get(session, f"source_enabled.{name}"):
                    continue
                state = session.get(SourceState, name)
                if state is not None and state.next_run_at is not None and state.next_run_at > now:
                    continue
                await _run_source(session, name, source, now)
        except Exception:  # noqa: BLE001
            log.exception("source %s: unexpected error in cycle", name)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info("worker starting")
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.archive_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(f"sqlite:///{settings.data_dir / 'app.db'}")
    init_db(engine)
    with SessionLocal() as session:
        downloader.reset_stuck(session)
        source_tests.fail_interrupted(session)
    last_purge = float("-inf")
    async with httpx.AsyncClient(timeout=30) as http:
        # Settings-page "Test" buttons run alongside polling, not behind it.
        tests_task = asyncio.create_task(source_tests.run_forever(SessionLocal, settings.data_dir, http))  # noqa: F841
        while True:
            try:
                with SessionLocal() as session:
                    sources = build_sources(session, settings.data_dir, http)
                await run_cycle(SessionLocal, sources, datetime.now(timezone.utc))
                await downloader.process_queue(SessionLocal, settings.archive_dir)
                if time.monotonic() - last_purge >= PURGE_INTERVAL_S:
                    with SessionLocal() as session:
                        retention.purge(session, datetime.now(timezone.utc))
                        session.commit()
                    last_purge = time.monotonic()
            except Exception:  # noqa: BLE001
                log.exception("worker loop iteration failed")
            await asyncio.sleep(LOOP_SLEEP_S)
