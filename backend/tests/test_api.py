import json

import openai
import psycopg
import pytest
from fastapi.testclient import TestClient

from billmilan import db, settings
from billmilan.accounts import make_admin
from billmilan.api import app
from billmilan.photo_queue import read_one
from billmilan.settings import BACKEND
from tests.test_check import GOOD, SHOP
from tests.test_vision import ai, failure, photo  # noqa: F401 (ai is a fixture)

GSTR2B = (BACKEND / "samples/gstr2b.json").read_text("utf-8")
OTHER_SHOP = "36HDWXP6319L1Z1"
PASSWORD = "a long test password"
NOVEMBER = "/months/2026-11"
pytestmark = pytest.mark.usefixtures("database")


def new_shop(email="shop@example.com", gstin=SHOP) -> TestClient:
    client = TestClient(app, base_url="http://testserver")
    assert client.post("/sign-up", json={"email": email, "password": PASSWORD}).status_code == 204
    assert client.put("/shop", json={"gstin": gstin, "name": "Test shop"}).status_code == 204
    return client


def upload(client, data=None, name="bill.jpg", month=NOVEMBER):
    return client.post(f"{month}/photos", files={"photo": (name, data or photo())})


def add_gstr2b(client, month=NOVEMBER, content=GSTR2B):
    return client.put(f"{month}/gstr2b", json={"name": "gstr2b.json", "content": content})


# ---------- accounts ----------

def test_sign_up_in_and_out():
    client = new_shop("Someone@Example.com")
    assert client.get("/me").json()["shop"] == {"gstin": SHOP, "name": "Test shop"}
    client.post("/sign-out")
    assert client.get("/me").status_code == 401
    assert client.post("/sign-in", json={"email": "someone@example.com", "password": PASSWORD}).status_code == 204
    assert client.get("/me").json()["email"] == "someone@example.com"


def test_old_cookie_does_not_work_after_signing_out():
    client = new_shop()
    cookie = client.cookies["bm_session"]
    client.post("/sign-out")
    assert TestClient(app, cookies={"bm_session": cookie}).get("/me").status_code == 401


def test_cookie_can_not_be_read_by_scripts():
    reply = TestClient(app).post("/sign-up", json={"email": "a@example.com", "password": PASSWORD})
    assert "HttpOnly" in reply.headers["set-cookie"] and "SameSite=lax" in reply.headers["set-cookie"]


def test_wrong_password_and_unknown_email_look_the_same():
    new_shop()
    client = TestClient(app)
    wrong = client.post("/sign-in", json={"email": "shop@example.com", "password": "wrong"})
    unknown = client.post("/sign-in", json={"email": "nobody@example.com", "password": "wrong"})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json()) == (400, {"detail": "The email or password is not correct."})


def test_guessing_passwords_is_stopped_but_only_for_that_network(monkeypatch):
    monkeypatch.setattr(settings, "WRONG_PASSWORDS", 2)
    new_shop()
    monkeypatch.setattr(settings, "WEB_SECRET", "secret")
    client = TestClient(app, headers={"x-web-secret": "secret", "x-visitor-address": "9.9.9.9"})
    login = {"email": "shop@example.com", "password": PASSWORD}
    guess = lambda: client.post("/sign-in", json={**login, "password": "wrong"}).status_code
    assert client.post("/sign-in", json=login).status_code == 204  # a right password is not counted
    assert [guess(), guess(), guess()] == [400, 400, 429]
    assert client.post("/sign-in", json=login).status_code == 429
    assert client.post("/sign-in", json=login, headers={"x-visitor-address": "1.2.3.4"}).status_code == 204


@pytest.mark.parametrize("login", [{"email": "no-email", "password": PASSWORD}, {"email": "a@example.com", "password": "short"}])
def test_bad_sign_up(login):
    assert TestClient(app).post("/sign-up", json=login).status_code == 422


def test_everything_needs_an_account():
    client = TestClient(app)
    for method, path in [("GET", NOVEMBER), ("POST", f"{NOVEMBER}/photos"), ("GET", f"{NOVEMBER}/report"), ("GET", "/numbers"), ("PUT", "/shop")]:
        assert client.request(method, path).status_code == 401, path


def test_deleting_the_account_deletes_everything():
    client = new_shop()
    upload(client)
    add_gstr2b(client)
    assert client.post("/delete-account", json={"password": "wrong"}).status_code == 400
    assert client.post("/delete-account", json={"password": PASSWORD}).status_code == 204
    with db.connect() as conn:
        for table in ("users", "sessions", "shops", "bills", "statements"):
            assert conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] == 0, table


# ---------- each shop sees only its own data ----------

def test_another_shop_gets_not_found():
    mine, other = new_shop(), new_shop("other@example.com", OTHER_SHOP)
    bill = upload(mine).json()["id"]
    assert upload(mine).status_code == 422
    assert upload(other).status_code == 201  # the same photo in another shop is no duplicate
    assert len(other.get(NOVEMBER).json()["bills"]) == 1
    fields = GOOD.model_dump()
    for method, path, body in [
        ("GET", "/photo", None), ("PUT", "", fields), ("POST", "/keep", None), ("POST", "/read-again", None),
        ("POST", "/answer", {"answer": "same", "entry_key": "x"}), ("DELETE", "", None),
    ]:
        assert other.request(method, f"/bills/{bill}{path}", json=body).status_code == 404, path
    assert mine.get(f"/bills/{bill}/photo").headers["content-type"] == "image/jpeg"


def test_database_separates_shops_even_if_the_query_forgets_to():
    mine, other = new_shop(), new_shop("other@example.com", OTHER_SHOP)
    for client in (mine, other):
        upload(client)
    with db.connect() as conn:
        a, b = [row["id"] for row in conn.execute("SELECT id FROM shops ORDER BY gstin")]
    with db.connect_as_shop(a) as conn:
        assert {row["shop_id"] for row in conn.execute("SELECT shop_id FROM bills")} == {a}
        assert conn.execute("DELETE FROM bills").rowcount == 1
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.connect_as_shop(a) as conn:
        conn.execute("INSERT INTO bills (shop_id, month, label, state) VALUES (%s, '2026-11-01', 'x', 'read')", (b,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.connect_as_shop(a) as conn:
        conn.execute("SELECT * FROM users")
    with db.connect() as conn:  # the role ended with its transaction
        assert conn.execute("SELECT count(*) AS n FROM bills").fetchone()["n"] == 1


# ---------- bills ----------

def test_from_photo_to_report(ai):  # noqa: F811
    client = new_shop()
    ai.replies.append(GOOD.model_copy(update={"total": "1"}).model_dump_json())
    assert upload(client).json()["state"] == "waiting"
    assert "not read yet" in (add_gstr2b(client), client.get(f"{NOVEMBER}/report"))[1].json()["detail"]
    read_one()
    bill, = client.get(NOVEMBER).json()["bills"]
    assert (bill["state"], list(bill["checked"]["problems"])) == ("read", ["total"])
    assert "not finished" in client.get(f"{NOVEMBER}/report").json()["detail"]
    assert client.post(f"/bills/{bill['id']}/keep").json()["kept"]
    result = client.get(f"{NOVEMBER}/report").json()["results"][0]
    assert (result["status"], result["bill_id"], result["answer"]) == ("Probably the same bill", bill["id"], None)

    client.post(f"/bills/{bill['id']}/answer", json={"answer": "same", "entry_key": result["entry_key"]})
    assert client.get(f"{NOVEMBER}/report").json()["results"][0]["answer"] == "same"
    corrected = client.put(f"/bills/{bill['id']}", json=GOOD.model_dump()).json()
    assert corrected["checked"]["problems"] == {} and not corrected["kept"]
    assert client.get(f"{NOVEMBER}/report").json()["results"][0]["answer"] is None  # a changed bill is asked again


def test_bill_that_misses_a_value_can_not_be_kept():
    client = new_shop()
    bill = client.post(f"{NOVEMBER}/bills", json=GOOD.model_copy(update={"bill_date": None}).model_dump()).json()
    assert client.post(f"/bills/{bill['id']}/keep").status_code == 422


def test_months_are_separate():
    client = new_shop()
    client.post(f"{NOVEMBER}/bills", json=GOOD.model_dump())
    assert client.get("/months/2026-12").json() == {"bills": [], "gstr2b": None}
    for bad in ("2026-13", "november", "2026", "99999-1"):
        assert client.get(f"/months/{bad}").status_code == 404


def test_wrong_gstr2b_files():
    client = new_shop()
    assert "is for November 2026, not December 2026" in add_gstr2b(client, "/months/2026-12").json()["detail"]
    assert "another GST number" in add_gstr2b(client, content=GSTR2B.replace(SHOP, OTHER_SHOP)).json()["detail"]
    assert add_gstr2b(client, content="{}").status_code == 422
    assert client.get(NOVEMBER).json()["gstr2b"] is None


def test_daily_photo_limit(monkeypatch):
    monkeypatch.setattr(settings, "PHOTOS_PER_SHOP", 2)
    client = new_shop()
    sizes = [(60, 80 + i) for i in range(4)]
    assert upload(client, photo(sizes[0])).status_code == 201
    assert upload(client, photo(sizes[0])).status_code == 422  # a duplicate and a bad file don't count
    assert upload(client, b"hello").status_code == 422
    assert upload(client, photo(sizes[1])).status_code == 201
    assert upload(client, photo(sizes[2])).status_code == 429
    assert upload(new_shop("other@example.com", OTHER_SHOP), photo(sizes[3])).status_code == 201


def test_huge_requests_are_refused():
    client = new_shop()
    assert upload(client, b"x" * 4_000_001).status_code == 422
    assert client.put(f"{NOVEMBER}/gstr2b", content=b"x" * 4_400_001).status_code == 413
    assert "bigger than 1 MB" in add_gstr2b(client, content="x" * 1_000_001).json()["detail"]
    assert client.post(f"{NOVEMBER}/bills", json=GOOD.model_copy(update={"total": "1" * 121}).model_dump()).status_code == 422


def test_daily_gstr2b_limit(monkeypatch):
    monkeypatch.setattr(settings, "GSTR2B_PER_SHOP", 1)
    client = new_shop()
    assert [add_gstr2b(client).status_code, add_gstr2b(client).status_code] == [204, 429]


def test_photos_are_deleted_after_a_while_but_not_the_values():
    client = new_shop()
    old, new, unread = [upload(client, photo((60, 80 + i))).json()["id"] for i in range(3)]
    client.put(f"/bills/{old}", json=GOOD.model_dump())
    client.put(f"/bills/{new}", json=GOOD.model_dump())
    with db.connect() as conn:
        conn.execute("UPDATE bills SET created_at = now() - interval '61 days' WHERE id IN (%s, %s)", (old, unread))
    db.delete_old()
    assert [b["has_photo"] for b in client.get(NOVEMBER).json()["bills"] if b["id"] == old] == [False]
    assert client.get(f"/bills/{old}/photo").status_code == 404
    assert client.get(f"/bills/{new}/photo").status_code == client.get(f"/bills/{unread}/photo").status_code == 200


# ---------- online ----------

def test_bills_are_not_kept_in_any_cache():
    assert new_shop().get(NOVEMBER).headers["cache-control"] == "private, no-store"

def test_api_answers_only_the_website(monkeypatch):
    monkeypatch.setattr(settings, "WEB_SECRET", "secret")
    client = TestClient(app)
    assert client.get("/sample").status_code == client.get("/docs").status_code == 403
    assert client.get("/sample", headers={"x-web-secret": "wrong"}).status_code == 403
    assert client.get("/sample", headers={"x-web-secret": "secret"}).status_code == 200


def test_api_does_not_start_online_without_the_secret(monkeypatch):
    monkeypatch.setattr(settings, "PRODUCTION", True)
    with pytest.raises(RuntimeError, match="WEB_SECRET"), TestClient(app):
        pass


def test_open_page_reads_photos_when_there_is_no_worker(ai, monkeypatch):  # noqa: F811
    client = new_shop()
    upload(client)
    assert client.post("/work").json() == {"found": False}  # the worker does it
    monkeypatch.setattr(settings, "READS_IN_BACKGROUND", False)
    ai.replies.append(GOOD.model_dump_json())
    assert client.post("/work").json() == {"found": True}
    assert client.get(NOVEMBER).json()["bills"][0]["state"] == "read"
    assert client.post("/work").json() == {"found": False}
    assert TestClient(app).post("/work").status_code == 401


# ---------- numbers ----------

def test_numbers_are_only_for_admins(ai):  # noqa: F811
    client = new_shop()
    assert client.get("/numbers").status_code == 404
    make_admin("shop@example.com")
    assert client.get("/numbers").json()["middle_seconds"] is None  # nothing read yet

    ai.replies.extend(["{}", GOOD.model_dump_json(), failure(openai.RateLimitError, 429)])
    upload(client, photo((61, 80)))
    upload(client, photo((62, 80)))
    read_one(), read_one()
    page = client.get("/numbers").json()
    assert {row["outcome"]: row["count"] for row in page["outcomes"]} == {"read": 1, "wrong shape": 1, "limit reached": 1}
    assert (page["read"], page["needed_review"], page["waiting"], page["photos_today"]) == (1, 0, 1, 2)
    # Two replies with 2,500 + 200 tokens each: 5000 x $0.80 + 400 x $4.00, per million
    assert (page["tokens"], page["cost_dollars"]) == (5400, "0.0056")


# ---------- the sample shop needs no account ----------

def test_sample_shop_from_start_to_result():
    client = TestClient(app)
    sample = client.get("/sample").json()
    assert len(sample["photos"]) == 14
    first = client.get(f"/sample/photos/{sample['photos'][0]['name']}")
    assert first.headers["content-type"] == "image/jpeg"
    ready = [p["fields"] for p in sample["photos"] if not p["problems"]]
    report = client.post("/sample/report", json={"bills": ready}).json()
    assert report["period_end"] == "2026-11-30" and report["not_checked"] == {"credit or debit notes": 1}
    assert sum(float(r["at_risk"]) for r in report["results"]) == pytest.approx(22560.22, abs=1)
    differ, = [r for r in report["results"] if r["status"] == "Amounts differ"]
    assert (differ["bill"]["tax"], differ["entry"]["tax"], differ["bill"]["date"]) == ("11520.00", "8280", "2026-11-18")
    assert client.post("/sample/check", json={"fields": GOOD.model_dump()}).json()["problems"] == {}


@pytest.mark.parametrize("name", ["..%2F..%2F.env", "../../.env", "README.md", "15.jpg"])
def test_other_files_are_not_served(name):
    assert TestClient(app).get(f"/sample/photos/{name}").status_code == 404
