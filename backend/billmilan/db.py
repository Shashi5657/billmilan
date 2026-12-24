"""Connections to PostgreSQL."""

import atexit
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import settings


@lru_cache(maxsize=1)
def _pool() -> ConnectionPool:
    # Opening a connection is slow, so a few stay open and are shared, like pg.Pool in Node.
    pool = ConnectionPool(
        settings.DATABASE_URL, min_size=1, max_size=8, timeout=5, open=True,
        # Online, the database closes sleeping connections, so test one before using it. Its pooler
        # shares connections between servers, so statements are not prepared on one of them.
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
    )
    atexit.register(pool.close)
    return pool


@contextmanager
def connect():
    """One transaction: everything in the block is saved, or nothing is. Sees every shop."""
    with _pool().connection() as conn:
        yield conn


@contextmanager
def connect_as_shop(shop_id: UUID):
    """The same, but the database shows and changes only this shop's bills (see schema.sql)."""
    with connect() as conn:
        # "true" and LOCAL: both end with the transaction, so the next request can't inherit them.
        conn.execute("SELECT set_config('app.shop_id', %s, true)", (str(shop_id),))
        conn.execute("SET LOCAL ROLE billmilan_shop")
        yield conn


def delete_old() -> None:
    """Runs when the server starts. Deletes what is no longer needed."""
    with connect() as conn:
        conn.execute("""UPDATE bills SET photo = NULL WHERE photo IS NOT NULL AND state = 'read'
                        AND created_at < now() - make_interval(days => %s)""", (settings.PHOTO_DAYS,))
        conn.execute("DELETE FROM usage WHERE window_start < now() - interval '2 days'")
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")


def create_tables() -> None:
    with psycopg.connect(settings.DATABASE_URL, connect_timeout=5) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261224)")  # two servers may start at once
        conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
