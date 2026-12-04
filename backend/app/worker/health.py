import random as _random
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy.orm import Session

from app.models import SourceState
from app.sources.base import NeedsSetup

MAX_BACKOFF_MIN = 360
QUIET_AFTER = timedelta(hours=72)


def _get_state(session: Session, source: str) -> SourceState:
    state = session.get(SourceState, source)
    if state is None:
        state = SourceState(
            source=source, consecutive_failures=0, needs_setup=False, using_fallback=False
        )
        session.add(state)
    return state


def record_success(session: Session, source: str, now: datetime) -> None:
    state = _get_state(session, source)
    state.consecutive_failures = 0
    state.last_error = None
    state.needs_setup = False
    state.last_success_at = now
    session.flush()


def record_failure(session: Session, source: str, err: Exception, now: datetime) -> None:
    state = _get_state(session, source)
    if isinstance(err, NeedsSetup):
        state.needs_setup = True
    else:
        state.consecutive_failures = (state.consecutive_failures or 0) + 1
    state.last_error = str(err)[:500]
    session.flush()


def status(
    state: SourceState, now: datetime, interval_min: int = 15
) -> Literal["setup", "red", "yellow", "green", "off"]:
    failures = state.consecutive_failures or 0
    if state.needs_setup:
        return "setup"
    if failures >= 3:
        return "red"
    if failures >= 1 or state.using_fallback:
        return "yellow"
    if (
        state.last_new_item_at is not None
        and now - state.last_new_item_at > QUIET_AFTER
        and state.last_success_at is not None
        and now - state.last_success_at <= timedelta(minutes=interval_min * 2)
    ):
        return "yellow"
    return "green"


def next_run(
    interval_min: int, failures: int, now: datetime, jitter: bool, rng=_random
) -> datetime:
    minutes = float(interval_min)
    if failures >= 3:
        minutes = min(interval_min * 2 ** (failures - 2), MAX_BACKOFF_MIN)
    if jitter:
        minutes *= rng.uniform(0.8, 1.2)
    return now + timedelta(minutes=minutes)
