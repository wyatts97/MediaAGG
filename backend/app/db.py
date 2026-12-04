from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.models import Base

SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"timeout": 5, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    SessionLocal.configure(bind=engine)
    return engine


_FTS_STATEMENTS = [
    """CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
        title, author, source, content='items', content_rowid='id')""",
    """CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
        INSERT INTO items_fts(rowid, title, author, source)
        VALUES (new.id, new.title, new.author, new.source);
    END""",
    """CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
        INSERT INTO items_fts(items_fts, rowid, title, author, source)
        VALUES ('delete', old.id, old.title, old.author, old.source);
    END""",
    """CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
        INSERT INTO items_fts(items_fts, rowid, title, author, source)
        VALUES ('delete', old.id, old.title, old.author, old.source);
        INSERT INTO items_fts(rowid, title, author, source)
        VALUES (new.id, new.title, new.author, new.source);
    END""",
]


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for stmt in _FTS_STATEMENTS:
            conn.execute(text(stmt))
