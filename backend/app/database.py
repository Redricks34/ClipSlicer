from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


def configure_sqlite_pragmas(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()


def create_app_engine(settings: Settings | None = None) -> Engine:
    cfg = settings or get_settings()
    if cfg.is_sqlite:
        # Ensure parent directory exists for SQLite file
        db_url = cfg.database_url
        if db_url.startswith("sqlite:///"):
            rel_or_abs = db_url.replace("sqlite:///", "", 1)
            if rel_or_abs and rel_or_abs != ":memory:":
                Path(rel_or_abs).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            cfg.database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )
        configure_sqlite_pragmas(engine)
        return engine
    return create_engine(cfg.database_url, pool_pre_ping=True, future=True)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine, _session_factory
    if _engine is None:
        _engine = create_app_engine(settings)
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _engine


def reset_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    get_engine(settings)
    assert _session_factory is not None
    return _session_factory


def init_db(settings: Settings | None = None) -> None:
    import app.models  # noqa: F401

    engine = get_engine(settings)
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
