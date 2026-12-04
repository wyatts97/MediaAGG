from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import settings_store
from app.api import get_session, get_settings
from app.api.auth import require_auth
from app.config import Settings
from app.models import SOURCES, Item, Keyword, SourceState
from app.sources import x_accounts
from app.worker import health
from app.worker.quota import DAILY_LIMIT, projected_units

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get("/sources")
def list_sources(session: Session = Depends(get_session)):
    now = datetime.now(timezone.utc)
    unread = dict(
        session.execute(
            select(Item.source, func.count())
            .where(Item.seen.is_(False), Item.hidden.is_(False))
            .group_by(Item.source)
        ).all()
    )
    sources = []
    for name in SOURCES:
        interval = settings_store.get(session, f"poll_interval_min.{name}")
        enabled = settings_store.get(session, f"source_enabled.{name}")
        state = session.get(SourceState, name) or SourceState(
            source=name, consecutive_failures=0, needs_setup=False, using_fallback=False
        )
        sources.append(
            {
                "name": name,
                "enabled": enabled,
                "status": health.status(state, now, interval_min=interval) if enabled else "off",
                "last_success_at": state.last_success_at,
                "last_error": state.last_error,
                "unread_count": unread.get(name, 0),
                "interval_min": interval,
            }
        )
    n_keywords = session.scalar(
        select(func.count()).select_from(Keyword).where(Keyword.deleted_at.is_(None))
    )
    yt_interval = settings_store.get(session, "poll_interval_min.youtube")
    return {
        "sources": sources,
        "youtube_quota": {
            "projected": projected_units(n_keywords, yt_interval),
            "limit": DAILY_LIMIT,
        },
    }


class XAccountIn(BaseModel):
    username: str
    cookies: str


def _pool(settings: Settings):
    return settings.data_dir / "x_accounts.db"


@router.get("/x/accounts")
async def list_x_accounts(settings: Settings = Depends(get_settings)):
    return await x_accounts.list(_pool(settings))


@router.post("/x/accounts", status_code=201)
async def add_x_account(body: XAccountIn, settings: Settings = Depends(get_settings)):
    if not body.username.strip():
        raise HTTPException(status_code=400, detail="Username is required")
    try:
        await x_accounts.add(_pool(settings), body.username.strip(), body.cookies)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"username": body.username.strip()}


@router.delete("/x/accounts/{username}", status_code=204)
async def remove_x_account(username: str, settings: Settings = Depends(get_settings)):
    await x_accounts.remove(_pool(settings), username)
