"""DB-backed settings: the web UI edits them, the worker re-reads each cycle."""
import copy
import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import Setting

_SOURCES = ("youtube", "reddit", "bluesky", "tiktok", "x")
_POLL = {"youtube": 30, "reddit": 5, "bluesky": 5, "tiktok": 15, "x": 15}

DEFAULTS: dict[str, Any] = {
    **{f"poll_interval_min.{s}": _POLL[s] for s in _SOURCES},
    **{f"source_enabled.{s}": True for s in _SOURCES},
    "archive.enabled": False,
    "archive.sources": {
        "youtube": True,
        "tiktok": True,
        "x": True,
        "reddit": False,
        "bluesky": False,
    },
    "archive.max_height": 1080,
    "archive.cap_gb": 500,
    "archive.when_full": "stop",
    "feed.retention_days": 30,
    "feed.hide_seen": False,
    "youtube.api_key": "",
    "reddit.client_id": "",
    "reddit.client_secret": "",
    "bluesky.handle": "",
    "bluesky.app_password": "",
    "tiktok.ms_token": "",
    "tiktok.cookies": "",
    "auth.password_hash": "",
}

SECRET_KEYS = {
    "youtube.api_key",
    "reddit.client_secret",
    "bluesky.app_password",
    "tiktok.ms_token",
    "tiktok.cookies",
}

_WHEN_FULL = {"stop", "delete_oldest"}
_MASK = "••••"


def get(session: Session, key: str) -> Any:
    if key not in DEFAULTS:
        raise KeyError(key)
    row = session.get(Setting, key)
    if row is None:
        return copy.deepcopy(DEFAULTS[key])
    return json.loads(row.value_json)


def set(session: Session, key: str, value: Any) -> None:  # noqa: A001
    """Validate and stage a value. Flushes but never commits."""
    if key not in DEFAULTS:
        raise KeyError(key)
    # type() equality keeps bool and int distinct.
    if type(value) is not type(DEFAULTS[key]):
        raise TypeError(
            f"{key} expects {type(DEFAULTS[key]).__name__}, got {type(value).__name__}"
        )
    if key == "archive.when_full" and value not in _WHEN_FULL:
        raise ValueError(f"archive.when_full must be one of {sorted(_WHEN_FULL)}")
    if type(value) is int and value < 1:
        raise ValueError(f"{key} must be at least 1")
    payload = json.dumps(value)
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value_json=payload))
    else:
        row.value_json = payload
    session.flush()


def all_public(session: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in DEFAULTS:
        if key == "auth.password_hash":
            continue
        value = get(session, key)
        if key in SECRET_KEYS and value:
            value = _MASK
        out[key] = value
    return out
