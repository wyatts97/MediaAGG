from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import settings_store
from app.api import get_session
from app.api.auth import require_auth

router = APIRouter(dependencies=[Depends(require_auth)])
_MASK = "••••"


@router.get("/settings")
def get_settings_route(session: Session = Depends(get_session)):
    return settings_store.all_public(session)


@router.patch("/settings")
def patch_settings(body: dict[str, Any], session: Session = Depends(get_session)):
    allowed = settings_store.all_public(session)
    unknown = [k for k in body if k not in allowed]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown or protected setting: {unknown[0]}")
    try:
        for key, value in body.items():
            if value == _MASK:
                continue
            settings_store.set(session, key, value)
    except (KeyError, TypeError, ValueError) as e:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    session.commit()
    return settings_store.all_public(session)
