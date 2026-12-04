from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import get_session
from app.api.auth import require_auth
from app.matching import parse_rule
from app.models import Keyword

router = APIRouter(dependencies=[Depends(require_auth)])


class KeywordIn(BaseModel):
    text: str


class KeywordOut(BaseModel):
    id: int
    text: str
    created_at: datetime


@router.get("/keywords", response_model=list[KeywordOut])
def list_keywords(session: Session = Depends(get_session)):
    return list(
        session.scalars(select(Keyword).where(Keyword.deleted_at.is_(None)).order_by(Keyword.id))
    )


@router.post("/keywords", status_code=201, response_model=KeywordOut)
def create_keyword(body: KeywordIn, session: Session = Depends(get_session)):
    text = body.text.strip()
    rule = parse_rule(text)
    if not (rule.words or rule.phrases):
        raise HTTPException(status_code=400, detail="Keyword needs at least one word or phrase")
    existing = session.scalar(select(Keyword).where(Keyword.text == text))
    if existing is not None:
        if existing.deleted_at is None:
            raise HTTPException(status_code=409, detail="Keyword already exists")
        existing.deleted_at = None
        kw = existing
    else:
        kw = Keyword(text=text)
        session.add(kw)
    session.commit()
    return kw


@router.delete("/keywords/{keyword_id}", status_code=204)
def delete_keyword(keyword_id: int, session: Session = Depends(get_session)):
    kw = session.get(Keyword, keyword_id)
    if kw is None or kw.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Keyword not found")
    kw.deleted_at = datetime.now(timezone.utc)
    session.commit()
