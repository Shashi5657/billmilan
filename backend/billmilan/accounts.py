"""Users, sign-in sessions and the shop of a user."""

import hashlib
import secrets
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from . import limits, settings
from .db import connect
from .gstin import is_valid

_hasher = PasswordHasher()
# Checked when the email is unknown, so both cases take equally long and reveal nothing.
_NOBODY = _hasher.hash(secrets.token_urlsafe(16))


class AccountProblem(Exception):
    """The message is written for the user."""


def _hash(token: str) -> str:
    # Only the hash is stored, so reading the database does not reveal a working session.
    return hashlib.sha256(token.encode()).hexdigest()


def sign_up(email: str, password: str, network: str) -> UUID:
    limits.use({limits.private_key("sign-up", network): settings.SIGN_UPS_PER_NETWORK},
               "Too many new accounts from this network today. Please try again tomorrow.")
    try:
        with connect() as conn:
            return conn.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                                (email.lower(), _hasher.hash(password))).fetchone()["id"]
    except psycopg.errors.UniqueViolation:
        raise AccountProblem("An account with this email already exists. Sign in instead.") from None


def sign_in(email: str, password: str, network: str) -> UUID:
    tries = limits.private_key("sign-in", email.lower(), network)
    limits.use({tries: settings.WRONG_PASSWORDS}, "Too many wrong passwords. Please try again in an hour.", "hour")
    with connect() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE email = %s", (email.lower(),)).fetchone()
    if not _is_right(password, user["password_hash"] if user else _NOBODY):
        raise AccountProblem("The email or password is not correct.")
    limits.give_back([tries], "hour")  # only wrong passwords count
    return user["id"]


def _is_right(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        return False


def start_session(user_id: UUID) -> str:
    token = secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
        conn.execute("INSERT INTO sessions VALUES (%s, %s, now() + make_interval(days => %s))",
                     (_hash(token), user_id, settings.SESSION_DAYS))
    return token


def end_session(token: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_hash(token),))


def user_of_session(token: str | None) -> dict | None:
    if not token:
        return None
    with connect() as conn:
        return conn.execute(
            """SELECT users.id, email, is_admin, shops.id AS shop_id, gstin, name AS shop_name
               FROM sessions JOIN users ON users.id = sessions.user_id
               LEFT JOIN shops ON shops.user_id = users.id
               WHERE token_hash = %s AND expires_at > now()""", (_hash(token),)).fetchone()


def save_shop(user_id: UUID, gstin: str, name: str) -> None:
    gstin = "".join(gstin.split()).upper()
    if not is_valid(gstin):
        raise AccountProblem("This GST number has a mistake. Compare it with your GST certificate.")
    with connect() as conn:
        conn.execute("""INSERT INTO shops (user_id, gstin, name) VALUES (%s, %s, %s)
                        ON CONFLICT (user_id) DO UPDATE SET gstin = excluded.gstin, name = excluded.name""",
                     (user_id, gstin, name.strip()))


def delete_account(user_id: UUID, password: str) -> None:
    """Also deletes the shop, its bills, photos and GSTR-2B files (ON DELETE CASCADE in schema.sql)."""
    with connect() as conn:
        user = conn.execute("SELECT password_hash FROM users WHERE id = %s", (user_id,)).fetchone()
        if not _is_right(password, user["password_hash"]):
            raise AccountProblem("The password is not correct.")
        conn.execute("DELETE FROM users WHERE id = %s", (user_id,))


def make_admin(email: str) -> bool:
    with connect() as conn:
        return conn.execute("UPDATE users SET is_admin = true WHERE email = %s", (email.lower(),)).rowcount > 0
