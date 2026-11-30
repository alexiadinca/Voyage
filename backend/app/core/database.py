import logging
from collections.abc import Generator
from functools import lru_cache
from typing import Literal

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

_PLACEHOLDER_MARKERS = ("your-project-ref", "[YOUR-DATABASE-PASSWORD]", "<YOUR-PASSWORD>")


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when a database operation is requested without a valid DATABASE_URL."""


def normalize_database_url(url: str) -> str:
    """Ensure PostgreSQL URLs use the installed psycopg v3 driver."""
    stripped = url.strip()
    if stripped.startswith("postgres://"):
        return stripped.replace("postgres://", "postgresql+psycopg://", 1)
    if stripped.startswith("postgresql://"):
        return stripped.replace("postgresql://", "postgresql+psycopg://", 1)
    return stripped


def is_database_configured(url: str | None = None) -> bool:
    """Return True when a non-placeholder DATABASE_URL is configured."""
    raw_url = (settings.database_url if url is None else url).strip()
    if not raw_url:
        return False
    return not any(marker in raw_url for marker in _PLACEHOLDER_MARKERS)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine for the configured database."""
    if not is_database_configured():
        raise DatabaseNotConfiguredError("DATABASE_URL is not configured.")

    database_url = normalize_database_url(settings.database_url)
    connect_args: dict[str, object] = {}
    if database_url.startswith("postgresql+psycopg://"):
        connect_args["connect_timeout"] = 5

    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def get_session_factory() -> sessionmaker[Session]:
    """Return a SQLAlchemy session factory bound to the configured engine."""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def reset_engine_cache() -> None:
    """Dispose and clear the cached engine (primarily for tests)."""
    if get_engine.cache_info().currsize > 0:
        engine = get_engine()
        engine.dispose()
    get_engine.cache_clear()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def check_db_connection() -> tuple[bool, Literal["connected", "unconfigured", "unavailable"]]:
    """Verify live database connectivity with a lightweight SELECT 1 query."""
    if not is_database_configured():
        return False, "unconfigured"

    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, "connected"
    except SQLAlchemyError:
        logger.exception("Database readiness check failed.")
        return False, "unavailable"
