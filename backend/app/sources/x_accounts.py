"""Manage the twscrape account pool (cookie-based X accounts)."""
import builtins
from pathlib import Path

from twscrape import AccountsPool


async def add(pool_path: Path, username: str, cookies: str) -> None:
    """Add or update an account from a browser cookie string.

    Raises ValueError if the cookies lack auth_token/ct0. Accounts added this way
    are active immediately; no login is attempted.
    """
    await AccountsPool(str(pool_path)).add_account_cookies(username, cookies)


async def list(pool_path: Path) -> builtins.list[dict]:  # noqa: A001
    info = await AccountsPool(str(pool_path)).accounts_info()
    return [
        {"username": a["username"], "active": bool(a["active"]), "last_used": a["last_used"]}
        for a in info
    ]


async def remove(pool_path: Path, username: str) -> None:
    await AccountsPool(str(pool_path)).delete_accounts(username)
