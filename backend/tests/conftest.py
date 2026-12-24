"""Every test run makes its own database, so it can't touch saved bills or another test run."""

import os

SERVER = os.getenv("TEST_SERVER") or "postgresql://billmilan:billmilan@127.0.0.1:5434"
os.environ["DATABASE_URL"] = f"{SERVER}/billmilan_test_{os.getpid()}"

import psycopg
import pytest

from billmilan import db, settings


@pytest.fixture(scope="session")
def tables():
    name = settings.DATABASE_URL.rsplit("/", 1)[1]
    try:
        main = psycopg.connect(f"{SERVER}/postgres", autocommit=True, connect_timeout=3)
        main.execute(f"CREATE DATABASE {name}")
    except psycopg.OperationalError:
        pytest.fail("The database is not running. Start it with: docker compose up -d --wait")
    db.create_tables()
    db.create_tables()  # starting the server a second time must also work
    yield
    db._pool().close()
    main.execute(f"DROP DATABASE {name} WITH (FORCE)")
    main.close()


@pytest.fixture
def database(tables):
    with db.connect() as conn:
        conn.execute("TRUNCATE users, ai_calls, usage CASCADE")
