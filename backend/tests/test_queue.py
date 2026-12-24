"""The queue must never lose a photo, read it twice at the same time, or stop."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import openai
import pytest

from billmilan import db, photo_queue
from billmilan.photo_queue import MAX_ATTEMPTS, finish, read_one, take_next
from tests.test_api import NOVEMBER, OTHER_SHOP, new_shop, upload
from tests.test_check import GOOD
from tests.test_vision import ai, failure, photo  # noqa: F401 (ai is a fixture)

pytestmark = pytest.mark.usefixtures("database")


def sql(query: str):
    with db.connect() as conn:
        result = conn.execute(query)
        return result.fetchall() if result.description else None


def add(client, number: int) -> list[str]:
    return [upload(client, photo((60, 80 + i))).json()["id"] for i in range(number)]


def skip_the_wait():
    sql("UPDATE bills SET next_try_at = now()")


def test_shops_take_turns():
    a, b = new_shop(), new_shop("other@example.com", OTHER_SHOP)
    first, second = add(a, 2)
    other, = add(b, 1)
    assert [str(take_next()["id"]) for _ in range(3)] == [first, other, second]
    assert take_next() is None


def test_many_workers_never_get_the_same_photo():
    add(new_shop(), 12)
    with ThreadPoolExecutor(6) as workers:
        jobs = [job["id"] for job in workers.map(lambda _: take_next(), range(12)) if job]
    assert len(jobs) == len(set(jobs))
    while job := take_next():  # a worker may find a row locked and get nothing: then it asks again
        jobs.append(job["id"])
    assert len(set(jobs)) == len(jobs) == 12


def test_photo_is_read_again_if_the_server_stopped_halfway(ai):  # noqa: F811
    client = new_shop()
    add(client, 1)
    stopped = take_next()  # this worker never finishes
    assert not read_one()  # still locked
    sql("UPDATE bills SET locked_until = now() - interval '1 second'")
    ai.replies.append(GOOD.model_dump_json())
    assert read_one()
    finish(stopped, "failed", error="too late")  # the first worker comes back: its result is ignored
    assert client.get(NOVEMBER).json()["bills"][0]["state"] == "read"


def test_photo_that_always_stops_the_server_is_given_up(ai):  # noqa: F811
    client = new_shop()
    add(client, 1)
    for _ in range(MAX_ATTEMPTS):
        assert take_next()
        sql("UPDATE bills SET locked_until = now() - interval '1 second'")
    read_one()
    assert client.get(NOVEMBER).json()["bills"][0]["state"] == "failed"
    assert ai.requests == []


def test_limit_pauses_every_photo_and_is_not_counted(ai):  # noqa: F811
    client = new_shop()
    add(client, 2)
    for _ in range(MAX_ATTEMPTS + 2):
        ai.replies.append(failure(openai.RateLimitError, 429, **{"retry-after": "3000"}))
        assert read_one()
        assert not read_one()  # the second photo waits too
        bills = client.get(NOVEMBER).json()["bills"]
        assert all(b["state"] == "waiting" and 2990 < b["wait_seconds"] <= 3001 for b in bills)
        skip_the_wait()


def test_other_problems_are_tried_again_with_longer_waits(ai):  # noqa: F811
    client = new_shop()
    bill, = add(client, 1)
    waits = []
    for _ in range(MAX_ATTEMPTS):
        ai.replies.append(failure(openai.InternalServerError, 503))
        read_one()
        waits.append(client.get(NOVEMBER).json()["bills"][0]["wait_seconds"])
        skip_the_wait()
    assert waits[0] < waits[1] < waits[2]
    assert client.get(NOVEMBER).json()["bills"][0]["error"] == "The AI provider is overloaded."
    ai.replies.append(GOOD.model_dump_json())
    assert client.post(f"/bills/{bill}/read-again").status_code == 204
    read_one()
    assert client.get(NOVEMBER).json()["bills"][0]["state"] == "read"


@pytest.mark.parametrize("change", ["typed", "removed"])
def test_person_is_faster_than_the_ai(ai, monkeypatch, change):  # noqa: F811
    client = new_shop()
    bill, = add(client, 1)
    typed = GOOD.model_copy(update={"bill_number": "TYPED-1"})

    def slow_ai(jpeg, log):
        if change == "typed":
            client.put(f"/bills/{bill}", json=typed.model_dump())
        else:
            client.delete(f"/bills/{bill}")
        return GOOD

    monkeypatch.setattr(photo_queue, "ask_ai", slow_ai)
    read_one()
    numbers = [b["checked"]["fields"]["bill_number"] for b in client.get(NOVEMBER).json()["bills"]]
    assert numbers == (["TYPED-1"] if change == "typed" else [])


def test_worker_goes_on_after_an_unexpected_error(monkeypatch):
    stop, calls = Event(), []

    def broken():
        calls.append(1)
        if len(calls) == 2:
            stop.set()
        raise RuntimeError("the database is restarting")

    monkeypatch.setattr(photo_queue, "read_one", broken)
    photo_queue.work(stop)
    assert len(calls) == 2
