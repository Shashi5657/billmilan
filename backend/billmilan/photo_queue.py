"""Reads the waiting photos in the background, one after the other (like BullMQ, but in PostgreSQL).

A bill is the job. Nothing gets lost: if the server stops while a photo is being read, the lock on
that bill ends by itself and the photo is read again.
"""

import logging
import threading
from datetime import date

from psycopg.types.json import Jsonb

from . import limits
from .check import check
from .db import connect
from .vision import AIBusy, AICall, AIProblem, ask_ai

log = logging.getLogger("billmilan.queue")
MAX_ATTEMPTS = 4
LOCK_SECONDS = 240  # longer than ask_ai can take: three requests of at most 60 seconds


def take_next() -> dict | None:
    """Take one bill. SKIP LOCKED: if two workers ask at the same moment, they get different bills."""
    with connect() as conn:
        return conn.execute(
            """WITH next AS (
                   SELECT bills.id FROM bills JOIN shops ON shops.id = shop_id
                   WHERE (state = 'waiting' AND next_try_at <= now())
                      OR (state = 'reading' AND locked_until < now())
                   ORDER BY last_read_at NULLS FIRST, created_at  -- shops take turns
                   LIMIT 1 FOR UPDATE OF bills SKIP LOCKED
               ), taken AS (
                   UPDATE bills SET state = 'reading', attempts = attempts + 1,
                          locked_until = now() + make_interval(secs => %s)
                   FROM next WHERE bills.id = next.id
                   RETURNING bills.id, shop_id, photo, attempts
               ), turn AS (
                   UPDATE shops SET last_read_at = clock_timestamp() FROM taken WHERE shops.id = taken.shop_id
               )
               SELECT taken.*, gstin FROM taken JOIN shops ON shops.id = taken.shop_id""", (LOCK_SECONDS,)).fetchone()


def finish(job: dict, state: str, **values) -> None:
    # "attempts" is the ticket: if the lock ended and another worker took over, this changes nothing.
    # The same if the person removed the bill or typed the values in the meantime.
    columns = "".join(f", {name} = %s" for name in values)
    with connect() as conn:
        conn.execute(f"UPDATE bills SET state = %s, locked_until = NULL{columns} WHERE id = %s AND state = 'reading' AND attempts = %s",
                     (state, *values.values(), job["id"], job["attempts"]))


def try_later(job: dict, seconds: float, everybody: bool) -> None:
    with connect() as conn:
        # Reaching the limit is not the photo's fault, so it does not count as an attempt.
        conn.execute("""UPDATE bills SET state = 'waiting', locked_until = NULL, attempts = attempts - %s,
                               next_try_at = now() + make_interval(secs => %s)
                        WHERE id = %s AND state = 'reading' AND attempts = %s""",
                     (int(everybody), seconds, job["id"], job["attempts"]))
        if everybody:
            conn.execute("""UPDATE bills SET next_try_at = greatest(next_try_at, now() + make_interval(secs => %s))
                            WHERE state = 'waiting'""", (seconds,))


def save_calls(calls: list[AICall], needs_review: bool | None) -> None:
    with connect() as conn:
        for c in calls:
            conn.execute("""INSERT INTO ai_calls (model, outcome, milliseconds, input_tokens, output_tokens, needs_review)
                            VALUES (%s, %s, %s, %s, %s, %s)""",
                         (c.model, c.outcome, c.milliseconds, c.input_tokens, c.output_tokens,
                          needs_review if c.outcome == "read" else None))


def read_one() -> bool:
    """Read one waiting photo. False if there is nothing to do."""
    job = take_next()
    if job is None:
        return False
    if job["attempts"] > MAX_ATTEMPTS:  # it stopped the server again and again
        finish(job, "failed", error="This photo could not be read. Type the bill by hand.")
        return True
    calls: list[AICall] = []
    needs_review = None
    try:
        printed = ask_ai(job["photo"], calls.append)
    except AIBusy as busy:
        if busy.limit_reached:
            try_later(job, busy.seconds, everybody=True)
        elif job["attempts"] < MAX_ATTEMPTS:
            try_later(job, busy.seconds * 2 ** (job["attempts"] - 1), everybody=False)  # 15, 30, 60 seconds
        else:
            finish(job, "failed", error=str(busy))
    except AIProblem as problem:
        finish(job, "failed", error=str(problem))
    else:
        needs_review = not check(printed, job["gstin"], date.today()).ready
        finish(job, "read", fields=Jsonb(printed.model_dump()))
    finally:
        save_calls(calls, needs_review)
    return True


def work(stop: threading.Event) -> None:
    """Runs next to the API in its own thread until the server stops."""
    limits.forget_old()
    while not stop.is_set():
        try:
            busy = read_one()
        except Exception:  # for example, the database is restarting: write it down and go on
            log.exception("The queue had a problem")
            busy = False
        if not busy:
            stop.wait(1)
