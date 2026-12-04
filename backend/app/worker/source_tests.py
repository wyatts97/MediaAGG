"""Run one-off source tests requested from the Settings page.

The web container only queues a SourceTest row; the worker runs it here so the
test uses the same network, browser and credentials as real polling.
Results are never ingested into the feed.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models import SourceState, SourceTest
from app.sources.base import NeedsSetup
from app.sources.registry import build_sources

log = logging.getLogger(__name__)

POLL_S = 2
TEST_TIMEOUT_S = 120
LOOKBACK = timedelta(days=7)


async def _run_one(test: SourceTest, sources: dict) -> tuple[bool, dict]:
    source = sources.get(test.source)
    if source is None:
        return False, {"error": f"unknown source {test.source}"}
    since = datetime.now(timezone.utc) - LOOKBACK
    try:
        raw = await asyncio.wait_for(source.search(test.query, since), TEST_TIMEOUT_S)
    except NeedsSetup as err:
        return False, {"error": f"Needs setup: {err or 'credentials missing'}"}
    except asyncio.TimeoutError:
        return False, {"error": f"Timed out after {TEST_TIMEOUT_S}s"}
    except Exception as err:  # noqa: BLE001 - report anything to the user
        return False, {"error": f"{type(err).__name__}: {str(err)[:500]}"}
    samples = [
        {"title": (r.title or "")[:200], "url": r.url, "media_type": r.media_type}
        for r in raw[:5]
    ]
    return True, {
        "count": len(raw),
        "samples": samples,
        "fallback": bool(getattr(source, "using_fallback", False)),
    }


def fail_interrupted(session) -> None:
    """Tests left 'running' by a worker restart will never finish; close them out."""
    for test in session.scalars(select(SourceTest).where(SourceTest.status == "running")):
        test.status = "done"
        test.ok = False
        test.result_json = json.dumps({"error": "Worker restarted during the test; run it again"})
    session.commit()


async def run_forever(session_factory: sessionmaker, data_dir, http: httpx.AsyncClient) -> None:
    while True:
        try:
            with session_factory() as session:
                test = session.scalars(
                    select(SourceTest).where(SourceTest.status == "pending").order_by(SourceTest.id)
                ).first()
                if test is not None:
                    test.status = "running"
                    session.commit()
                    log.info("source test %s (%s): searching %r", test.id, test.source, test.query)
                    sources = build_sources(session, data_dir, http)
                    ok, result = await _run_one(test, sources)
                    test.status = "done"
                    test.ok = ok
                    test.result_json = json.dumps(result)
                    if ok:
                        # The source works now: poll it on the next loop instead of
                        # waiting out the failure backoff (up to hours). The poll then
                        # clears the old error and fills the feed.
                        state = session.get(SourceState, test.source)
                        if state is not None:
                            state.next_run_at = None
                    session.commit()
                    log.info("source test %s (%s): ok=%s", test.id, test.source, ok)
                    continue
        except Exception:  # noqa: BLE001
            log.exception("source test runner failed")
        await asyncio.sleep(POLL_S)
