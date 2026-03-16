from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from bizchat_ai.core.config import Settings, get_settings

_ENGINE_CACHE: dict[str, Engine] = {}
_SESSION_FACTORY_CACHE: dict[str, sessionmaker] = {}


def _sqlite_connect_args(database_url: str) -> dict:
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def get_engine(settings: Settings | None = None) -> Engine:
    current_settings = settings or get_settings()
    if current_settings.database_url not in _ENGINE_CACHE:
        _ENGINE_CACHE[current_settings.database_url] = create_engine(
            current_settings.database_url,
            future=True,
            pool_pre_ping=True,
            connect_args=_sqlite_connect_args(current_settings.database_url),
        )
    return _ENGINE_CACHE[current_settings.database_url]


def get_session_factory(settings: Settings | None = None) -> sessionmaker:
    current_settings = settings or get_settings()
    if current_settings.database_url not in _SESSION_FACTORY_CACHE:
        _SESSION_FACTORY_CACHE[current_settings.database_url] = sessionmaker(
            bind=get_engine(current_settings),
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _SESSION_FACTORY_CACHE[current_settings.database_url]


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def reset_session_state() -> None:
    for engine in _ENGINE_CACHE.values():
        engine.dispose()
    _ENGINE_CACHE.clear()
    _SESSION_FACTORY_CACHE.clear()
