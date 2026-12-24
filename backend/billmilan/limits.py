"""Counts how often something happens, so nobody can use up the shared AI limit or guess passwords."""

import hashlib

from .db import connect


class LimitReached(Exception):
    """The message is written for the user."""


def private_key(*parts: str) -> str:
    # A hash, so that no list of email or network addresses is kept.
    return hashlib.sha256("|".join(["billmilan", *parts]).encode()).hexdigest()[:32]


def use(limits: dict[str, int], message: str, window: str = "day") -> None:
    """Add one to every counter, or to none of them if any is already at its limit."""
    with connect() as conn:  # an exception undoes everything in this transaction
        for key, limit in sorted(limits.items()):  # always the same order, so no deadlock
            added = conn.execute(
                """INSERT INTO usage (key, window_start, count) VALUES (%s, date_trunc(%s, now()), 1)
                   ON CONFLICT (key, window_start) DO UPDATE SET count = usage.count + 1
                   WHERE usage.count < %s RETURNING count""",
                (key, window, limit),
            ).fetchone()
            if added is None:
                raise LimitReached(message)


def give_back(keys: list[str], window: str = "day") -> None:
    with connect() as conn:
        conn.execute(
            """UPDATE usage SET count = greatest(count - 1, 0)
               WHERE window_start = date_trunc(%s, now()) AND key = ANY(%s)""", (window, keys))


def used(key: str, window: str = "day") -> int:
    with connect() as conn:
        row = conn.execute("SELECT count FROM usage WHERE key = %s AND window_start = date_trunc(%s, now())",
                           (key, window)).fetchone()
    return row["count"] if row else 0


def forget_old() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM usage WHERE window_start < now() - interval '2 days'")
