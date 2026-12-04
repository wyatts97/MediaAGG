from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.engine import Engine

from app.api import auth, items, keywords, media, sources
from app.api import settings as settings_api
from app.config import Settings
from app.db import init_db, make_engine

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "engine", None) is None:
            cfg = settings or Settings()
            cfg.data_dir.mkdir(parents=True, exist_ok=True)
            eng = make_engine(f"sqlite:///{cfg.data_dir / 'app.db'}")
            init_db(eng)
            app.state.engine = eng
        yield

    app = FastAPI(title="Media Aggregator", lifespan=lifespan)
    app.state.engine = engine

    app.include_router(auth.public, prefix="/api")
    for mod in (auth, items, keywords, settings_api, sources):
        app.include_router(mod.router, prefix="/api")
    app.include_router(media.router)

    @app.api_route("/api/{rest:path}", include_in_schema=False)
    def _api_404(rest: str):
        raise HTTPException(status_code=404, detail="Not found")

    if DIST.is_dir():
        @app.get("/{path:path}", include_in_schema=False)
        def _spa(path: str):
            candidate = (DIST / path).resolve()
            if path and candidate.is_relative_to(DIST.resolve()) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(DIST / "index.html")

    return app


app = create_app()
