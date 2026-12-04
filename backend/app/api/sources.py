import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import settings_store
from app.api import get_session, get_settings
from app.api.auth import require_auth
from app.config import Settings
from app.matching import parse_rule, search_query
from app.models import SOURCES, Item, Keyword, SourceState, SourceTest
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


class SourceTestIn(BaseModel):
    query: str | None = None


def _test_out(t: SourceTest) -> dict:
    return {
        "id": t.id,
        "source": t.source,
        "query": t.query,
        "status": t.status,
        "ok": t.ok,
        "result": json.loads(t.result_json) if t.result_json else None,
    }


@router.post("/sources/{name}/test", status_code=202)
def start_source_test(name: str, body: SourceTestIn | None = None,
                      session: Session = Depends(get_session)):
    """Queue a live search for the worker; results are not added to the feed."""
    if name not in SOURCES:
        raise HTTPException(status_code=404, detail="Unknown source")
    query = (body.query if body else None) or ""
    query = query.strip()
    if not query:
        kw = session.scalars(
            select(Keyword).where(Keyword.deleted_at.is_(None)).order_by(Keyword.id)
        ).first()
        query = search_query(parse_rule(kw.text)) if kw else ""
    query = query or "news"
    # Keep the table small: drop finished tests older than a day.
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    session.execute(delete(SourceTest).where(SourceTest.created_at < cutoff))
    test = SourceTest(source=name, query=query, status="pending")
    session.add(test)
    session.commit()
    return _test_out(test)


@router.get("/sources/tests/{test_id}")
def get_source_test(test_id: int, session: Session = Depends(get_session)):
    test = session.get(SourceTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Test not found")
    return _test_out(test)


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
