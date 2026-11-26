"""Database connection management (psycopg 3 connection pool)."""
import logging
import os
from contextlib import contextmanager

from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

log = logging.getLogger("coldchain.db")
_pool: ConnectionPool | None = None


def build_conninfo() -> str:
    """Credentials come from environment variables only - never hardcoded."""
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "coldchain"),
        user=os.getenv("POSTGRES_USER", "coldchain"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )


def init_pool() -> None:
    global _pool
    _pool = ConnectionPool(
        build_conninfo(),
        min_size=1,
        max_size=int(os.getenv("DB_POOL_MAX", "10")),
        kwargs={"row_factory": dict_row},
        open=False,
    )
    _pool.open(wait=True, timeout=30)
    log.info("Database pool opened")


def close_pool() -> None:
    if _pool is not None:
        _pool.close()
        log.info("Database pool closed")


@contextmanager
def get_conn():
    """Yield a pooled connection. Commits on success, rolls back on any exception."""
    if _pool is None:
        raise RuntimeError("Database pool is not initialised")
    with _pool.connection() as conn:
        yield conn


def get_db():
    """FastAPI dependency."""
    with get_conn() as conn:
        yield conn
