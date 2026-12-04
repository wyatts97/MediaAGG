from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api import get_session, get_settings
from app.api.auth import require_auth
from app.config import Settings
from app.models import Item

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get("/media/{item_id}")
def get_media(
    item_id: int,
    download: bool = False,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    item = session.get(Item, item_id)
    if item is None or item.archive_status != "done" or not item.archive_path:
        raise HTTPException(status_code=404, detail="Not found")
    path = Path(item.archive_path).resolve()
    if not path.is_relative_to(settings.archive_dir.resolve()):
        raise HTTPException(status_code=403, detail="Forbidden")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    if download:
        # Saves to disk under the archive's own name, e.g. "20261204 - Title [id].mp4".
        return FileResponse(path, filename=path.name, content_disposition_type="attachment")
    return FileResponse(path)
