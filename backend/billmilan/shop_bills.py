"""The saved bills and GSTR-2B files of one shop. Every query runs as that shop (see db.py)."""

import hashlib
from datetime import date
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from . import settings
from .bills import FileProblem
from .db import connect_as_shop
from .gstr2b import Statement, read_gstr2b
from .vision import PrintedText, prepare_photo

ON_SCREEN = """id, label, state, error, fields, kept, answer, answer_for, photo IS NOT NULL AS has_photo,
               greatest(0, extract(epoch FROM next_try_at - now()))::int AS wait_seconds"""


class NotFound(Exception):
    pass


def bills_of(shop_id: UUID, month: date) -> list[dict]:
    with connect_as_shop(shop_id) as conn:
        return conn.execute(f"SELECT {ON_SCREEN} FROM bills WHERE month = %s ORDER BY created_at", (month,)).fetchall()


def _check_room(conn) -> None:
    if conn.execute("SELECT count(*) AS n FROM bills").fetchone()["n"] >= settings.BILLS_PER_SHOP:
        raise FileProblem(f"You have {settings.BILLS_PER_SHOP} saved bills. Remove old ones first.")


def add_photo(shop_id: UUID, month: date, label: str, photo: bytes) -> dict:
    """Put a photo in the queue. A photo sent twice, for example after a lost connection, is stored once."""
    jpeg = prepare_photo(photo)
    with connect_as_shop(shop_id) as conn:
        _check_room(conn)
        try:
            return conn.execute(
                f"""INSERT INTO bills (shop_id, month, label, photo, photo_hash, state)
                    VALUES (%s, %s, %s, %s, %s, 'waiting') RETURNING {ON_SCREEN}""",
                (shop_id, month, label, jpeg, hashlib.sha256(photo).hexdigest())).fetchone()
        except psycopg.errors.UniqueViolation:
            raise FileProblem("This photo is already in your list.") from None


def add_typed(shop_id: UUID, month: date, fields: PrintedText) -> dict:
    with connect_as_shop(shop_id) as conn:
        _check_room(conn)
        return conn.execute(
            f"""INSERT INTO bills (shop_id, month, label, state, fields)
                VALUES (%s, %s, 'Typed by hand', 'read', %s) RETURNING {ON_SCREEN}""",
            (shop_id, month, Jsonb(fields.model_dump()))).fetchone()


def change(shop_id: UUID, bill_id: UUID, **values) -> dict:
    """The column names come from our own code, only the values come from outside."""
    columns = ", ".join(f"{name} = %s" for name in values)
    with connect_as_shop(shop_id) as conn:
        row = conn.execute(f"UPDATE bills SET {columns} WHERE id = %s RETURNING {ON_SCREEN}",
                           (*values.values(), bill_id)).fetchone()
    if row is None:
        raise NotFound
    return row


def correct(shop_id: UUID, bill_id: UUID, fields: PrintedText) -> dict:
    # A changed bill must be accepted and answered again.
    return change(shop_id, bill_id, fields=Jsonb(fields.model_dump()), state="read", error=None,
                  kept=False, answer=None, answer_for=None)


def read_again(shop_id: UUID, bill_id: UUID) -> None:
    with connect_as_shop(shop_id) as conn:
        if not conn.execute("""UPDATE bills SET state = 'waiting', attempts = 0, error = NULL, next_try_at = now()
                               WHERE id = %s AND state = 'failed'""", (bill_id,)).rowcount:
            raise NotFound


def one(shop_id: UUID, bill_id: UUID, columns: str = ON_SCREEN) -> dict:
    with connect_as_shop(shop_id) as conn:
        row = conn.execute(f"SELECT {columns} FROM bills WHERE id = %s", (bill_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def remove(shop_id: UUID, bill_id: UUID) -> None:
    with connect_as_shop(shop_id) as conn:
        if not conn.execute("DELETE FROM bills WHERE id = %s", (bill_id,)).rowcount:
            raise NotFound


# ---------- GSTR-2B ----------

def save_statement(shop_id: UUID, shop_gstin: str, month: date, name: str, content: str) -> None:
    statement = read_statement(content, shop_gstin)
    if statement.period_end.replace(day=1) != month:
        raise FileProblem(f"This GSTR-2B file is for {statement.period_end:%B %Y}, not {month:%B %Y}.")
    with connect_as_shop(shop_id) as conn:
        conn.execute("""INSERT INTO statements (shop_id, month, name, content) VALUES (%s, %s, %s, %s)
                        ON CONFLICT (shop_id, month) DO UPDATE SET name = excluded.name, content = excluded.content""",
                     (shop_id, month, name, content))


def read_statement(content: str, shop_gstin: str) -> Statement:
    statement = read_gstr2b(content)
    if statement.shop_gstin != shop_gstin:
        raise FileProblem(f"This GSTR-2B file belongs to another GST number: {statement.shop_gstin}")
    return statement


def statement_of(shop_id: UUID, month: date, column: str) -> str | None:
    with connect_as_shop(shop_id) as conn:
        row = conn.execute(f"SELECT {column} AS value FROM statements WHERE month = %s", (month,)).fetchone()
    return row["value"] if row else None
