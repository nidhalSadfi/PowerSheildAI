from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401  ensure models are registered

    Base.metadata.create_all(bind=engine)
    _apply_light_migrations()


def _apply_light_migrations() -> None:
    """Idempotent additive migrations for existing SQLite files.

    create_all() only creates missing tables; columns added to an existing
    table need an explicit ALTER. Keep this list additive-only.
    """
    from sqlalchemy import text

    additions = [
        ("recommendations", "status", "TEXT DEFAULT 'PROPOSED'"),
        ("machines", "essential", "BOOLEAN DEFAULT 0"),
        ("factories", "industry", "TEXT DEFAULT ''"),
    ]
    with engine.begin() as conn:
        for table, column, ddl in additions:
            cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}
            if cols and column not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
