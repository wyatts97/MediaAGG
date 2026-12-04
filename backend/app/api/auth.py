import hashlib
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import settings_store
from app.api import get_session, get_settings
from app.config import Settings

COOKIE = "session"
MAX_AGE = 30 * 24 * 3600
_hasher = PasswordHasher()


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="session")


def _fingerprint(session: Session) -> str:
    stored = settings_store.get(session, "auth.password_hash")
    if not stored:
        return "env"
    return hashlib.sha256(stored.encode()).hexdigest()[:16]


def _issue_cookie(response: Response, settings: Settings, session: Session) -> None:
    response.set_cookie(
        COOKIE,
        _serializer(settings).dumps({"u": 1, "fp": _fingerprint(session)}),
        max_age=MAX_AGE,
        httponly=True,
        samesite="lax",
    )


def require_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        try:
            data = _serializer(settings).loads(token, max_age=MAX_AGE)
            if isinstance(data, dict) and hmac.compare_digest(
                str(data.get("fp", "")), _fingerprint(session)
            ):
                return
        except BadSignature:
            pass
    raise HTTPException(status_code=401, detail="Not authenticated")


def _check_password(session: Session, settings: Settings, password: str) -> bool:
    stored = settings_store.get(session, "auth.password_hash")
    if stored:
        try:
            return _hasher.verify(stored, password)
        except (VerifyMismatchError, InvalidHashError):
            return False
    return hmac.compare_digest(password.encode(), settings.app_password.encode())


class LoginIn(BaseModel):
    password: str


class PasswordIn(BaseModel):
    current: str
    new: str


public = APIRouter()
router = APIRouter(dependencies=[Depends(require_auth)])


@public.post("/login", status_code=204)
def login(
    body: LoginIn,
    response: Response,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    if not _check_password(session, settings, body.password):
        raise HTTPException(status_code=401, detail="Invalid password")
    response = Response(status_code=204)
    _issue_cookie(response, settings, session)
    return response


@router.post("/logout", status_code=204)
def logout():
    response = Response(status_code=204)
    response.delete_cookie(COOKIE)
    return response


@router.put("/password", status_code=204)
def change_password(
    body: PasswordIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    if not _check_password(session, settings, body.current):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    if len(body.new) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")
    settings_store.set(session, "auth.password_hash", _hasher.hash(body.new))
    session.commit()
    response = Response(status_code=204)
    _issue_cookie(response, settings, session)
    return response
