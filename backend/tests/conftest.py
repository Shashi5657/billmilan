"""Every test run makes its own database, so it can't touch saved bills or another test run."""

import os

os.environ["DATABASE_URL"] = "postgresql://billmilan:billmilan@127.0.0.1:5434/billmilan_test_%d" % os.getpid()
os.environ["CLIENT_IP_HEADER"] = "x-test-ip"

import psycopg
import pytest

from billmilan import db, settings


@pytest.fixture(scope="session")
def tables():
    server, name = settings.DATABASE_URL.rsplit("/", 1)
    try:
        main = psycopg.connect(f"{server}/billmilan", autocommit=True, connect_timeout=3)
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
