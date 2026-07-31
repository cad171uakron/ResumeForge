from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import settings


def create_database_engine(
    database_url: str,
    *,
    pool_size: int = settings.database_pool_size,
    max_overflow: int = settings.database_max_overflow,
) -> Engine:
    """Build an engine that is safe for both local SQLite and PostgreSQL."""
    connect_args: dict[str, object] = {}
    engine_options: dict[str, object] = {
        "hide_parameters": True,
        "pool_pre_ping": True,
    }
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine_options["poolclass"] = StaticPool
    else:
        engine_options.update(
            {
                "pool_size": pool_size,
                "max_overflow": max_overflow,
                "pool_recycle": 300,
            }
        )

    configured_engine = create_engine(
        database_url,
        connect_args=connect_args,
        **engine_options,
    )
    if database_url.startswith("sqlite"):
        event.listen(
            configured_engine,
            "connect",
            _enable_sqlite_foreign_keys,
        )
    return configured_engine


def _enable_sqlite_foreign_keys(
    dbapi_connection,
    _connection_record,
) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


DATABASE_URL = settings.database_url
engine = create_database_engine(DATABASE_URL)


def database_is_ready(db: Session) -> bool:
    """Return readiness without leaking driver or connection details."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    return True


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
