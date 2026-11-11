"""Bounded SQLAlchemy connection pool and request-scoped connection helpers.

All queries go through sqlalchemy.text() with bound parameters; never format
user input into SQL strings.
"""

from contextlib import contextmanager

from sqlalchemy import create_engine, text

_engine = None


def init_engine(settings):
    global _engine
    _engine = create_engine(
        settings.database_url,
        connect_args=settings.connect_args(),
        pool_size=settings.pool_size,
        max_overflow=settings.max_overflow,
        pool_timeout=settings.pool_timeout,
        pool_recycle=1800,
        pool_pre_ping=True,
        hide_parameters=True,
    )
    return _engine


def get_engine():
    if _engine is None:
        raise RuntimeError("Database engine is not initialized")
    return _engine


def dispose_engine():
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None


def get_connection():
    """FastAPI dependency: a read connection returned to the pool afterwards."""
    with get_engine().connect() as connection:
        yield connection


@contextmanager
def transaction():
    """Write helper for auth/CRUD routers: commits on success, rolls back on error.

    Usage inside a route:
        with transaction() as conn:
            conn.execute(text("UPDATE ..."), {...})
            conn.execute(text("INSERT INTO Audit_Snapshot ..."), {...})
    Measurement triggers bump Dataset_Version.revision in the same transaction.
    """
    with get_engine().begin() as connection:
        yield connection


def dataset_revision(connection):
    row = connection.execute(text(
        "SELECT revision FROM Dataset_Version WHERE version_id = 1")).first()
    return None if row is None else int(row[0])
