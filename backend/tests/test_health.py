import random
from datetime import datetime, timedelta, timezone

from app.models import SourceState
from app.sources.base import NeedsSetup, SourceError
from app.worker.health import next_run, record_failure, record_success, status

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)


def test_three_failures_red(session):
    for _ in range(3):
        record_failure(session, "reddit", SourceError("boom"), NOW)
    st = session.get(SourceState, "reddit")
    assert st.consecutive_failures == 3
    assert st.last_error == "boom"
    assert status(st, NOW) == "red"


def test_two_failures_yellow(session):
    for _ in range(2):
        record_failure(session, "reddit", SourceError("boom"), NOW)
    assert status(session.get(SourceState, "reddit"), NOW) == "yellow"


def test_fallback_yellow():
    st = SourceState(source="x", using_fallback=True, consecutive_failures=0)
    assert status(st, NOW) == "yellow"


def test_needs_setup_never_red(session):
    for _ in range(5):
        record_failure(session, "tiktok", NeedsSetup(), NOW)
    st = session.get(SourceState, "tiktok")
    assert status(st, NOW) == "setup"
    assert st.consecutive_failures == 0


def test_success_resets(session):
    for _ in range(3):
        record_failure(session, "youtube", SourceError("e"), NOW)
    record_failure(session, "youtube", NeedsSetup(), NOW)
    record_success(session, "youtube", NOW)
    st = session.get(SourceState, "youtube")
    assert st.consecutive_failures == 0
    assert st.last_error is None
    assert st.needs_setup is False
    assert st.last_success_at == NOW
    assert status(st, NOW) == "green"


def test_quiet_72h_yellow():
    st = SourceState(
        source="x", consecutive_failures=0,
        last_success_at=NOW - timedelta(minutes=10),
        last_new_item_at=NOW - timedelta(hours=73),
    )
    assert status(st, NOW, interval_min=15) == "yellow"
    st.last_success_at = NOW - timedelta(minutes=31)
    assert status(st, NOW, interval_min=15) == "green"


def test_backoff_capped():
    assert next_run(15, 20, NOW, False) - NOW == timedelta(minutes=360)


def test_backoff_steps():
    assert next_run(15, 2, NOW, False) - NOW == timedelta(minutes=15)
    assert next_run(15, 3, NOW, False) - NOW == timedelta(minutes=30)
    assert next_run(15, 4, NOW, False) - NOW == timedelta(minutes=60)


def test_jitter_bounds():
    rng = random.Random(1)
    for _ in range(100):
        d = next_run(15, 0, NOW, True, rng) - NOW
        assert timedelta(minutes=12) <= d <= timedelta(minutes=18)
