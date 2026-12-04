from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import settings_store
from app.api import get_session
from app.api.auth import require_auth
from app.models import SOURCES, SourceState

router = APIRouter(dependencies=[Depends(require_auth)])
_MASK = "••••"


def _sources_for(key: str) -> set[str]:
    """Sources whose polling a setting affects: `tiktok.cookies`, `source_enabled.x`, ..."""
    prefix, _, rest = key.partition(".")
    if prefix in SOURCES:
        return {prefix}
    if prefix in ("source_enabled", "poll_interval_min") and rest in SOURCES:
        return {rest}
    return set()


@router.get("/settings")
def get_settings_route(session: Session = Depends(get_session)):
    return settings_store.all_public(session)


@router.patch("/settings")
def patch_settings(body: dict[str, Any], session: Session = Depends(get_session)):
    allowed = settings_store.all_public(session)
    unknown = [k for k in body if k not in allowed]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown or protected setting: {unknown[0]}")
    touched: set[str] = set()
    try:
        for key, value in body.items():
            if value == _MASK:
                continue
            if settings_store.get(session, key) != value:
                touched.update(_sources_for(key))
            settings_store.set(session, key, value)
    except (KeyError, TypeError, ValueError) as e:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    # New credentials, re-enabling or a new interval: poll those sources on the
    # worker's next loop instead of waiting out a failure backoff.
    for name in touched:
        state = session.get(SourceState, name)
        if state is not None:
            state.next_run_at = None
    session.commit()
    return settings_store.all_public(session)
