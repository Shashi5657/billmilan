import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from billmilan.api import app
from tests.test_check import GOOD, SHOP
from tests.test_vision import ai, failure, photo  # noqa: F401 (ai is a fixture)

GSTR2B = (Path(__file__).parent.parent / "samples/gstr2b.json").read_text("utf-8")
client = TestClient(app)


def upload(data: bytes):
    return client.post("/photos", files={"photo": ("bill.jpg", data)}, data={"shop_gstin": SHOP})


def test_shop_number():
    assert client.post("/shop", json={"shop_gstin": SHOP}).status_code == 200
    assert client.post("/shop", json={"shop_gstin": SHOP[:-1] + "9"}).status_code == 422


def test_photo_is_read_and_checked(ai):  # noqa: F811
    ai.replies.append(GOOD.model_copy(update={"total": "1"}).model_dump_json())
    reply = upload(photo()).json()
    assert reply["usable"] and list(reply["problems"]) == ["total"]
    assert reply["fields"]["bill_number"] == "INV-0012"


def test_busy_ai_tells_the_browser_when_to_come_back(ai):  # noqa: F811
    import openai
    ai.replies.append(failure(openai.RateLimitError, 429, **{"retry-after": "20"}))
    reply = upload(photo())
    assert (reply.status_code, reply.headers["retry-after"]) == (429, "21")
    ai.replies.append(failure(openai.RateLimitError, 429, **{"retry-after": "3000"}))
    assert upload(photo()).status_code == 503  # used up for today


def test_bad_and_huge_files(ai):  # noqa: F811
    assert upload(b"hello").status_code == 422
    assert upload(b"x" * 4_000_001).status_code == 422
    assert client.post("/match", content=b"x" * 8_000_001).status_code == 413
    assert ai.requests == []


def test_corrected_bill_is_checked_again():
    wrong = GOOD.model_copy(update={"total": "1"}).model_dump()
    assert client.post("/check", json={"shop_gstin": SHOP, "fields": wrong}).json()["problems"]
    assert not client.post("/check", json={"shop_gstin": SHOP, "fields": GOOD.model_dump()}).json()["problems"]


def test_sample_shop_from_start_to_result():
    sample = client.get("/sample").json()
    assert len(sample["photos"]) == 14
    first = client.get(f"/sample/photos/{sample['photos'][0]['name']}")
    assert first.headers["content-type"] == "image/jpeg"
    ready = [p["fields"] for p in sample["photos"] if not p["problems"]]
    report = client.post("/match", json={"shop_gstin": sample["shop_gstin"], "bills": ready, "gstr2b": sample["gstr2b"]}).json()
    assert report["period_end"] == "2026-11-30" and report["not_checked"] == {"credit or debit notes": 1}
    assert sum(float(r["at_risk"]) for r in report["results"]) == pytest.approx(22560.22, abs=1)
    differ, = [r for r in report["results"] if r["status"] == "Amounts differ"]
    assert (differ["bill"]["tax"], differ["entry"]["tax"], differ["bill"]["date"]) == ("11520.00", "8280", "2026-11-18")


@pytest.mark.parametrize("changes, text", [
    ({"shop_gstin": "37KRTXM4827D1ZP"}, "another GST number"),
    ({"gstr2b": "{}"}, "GSTR-2B"),
    ({"bills": [GOOD.model_copy(update={"bill_date": "?"}).model_dump()]}, "INV-0012 is not complete"),
])
def test_match_explains_what_is_wrong(changes, text):
    request = {"shop_gstin": SHOP, "bills": [GOOD.model_dump()], "gstr2b": GSTR2B, **changes}
    reply = client.post("/match", json=request)
    assert reply.status_code == 422 and text in json.dumps(reply.json())


@pytest.mark.parametrize("name", ["..%2F..%2F.env", "../../.env", "README.md", "15.jpg"])
def test_other_files_are_not_served(name):
    assert client.get(f"/sample/photos/{name}").status_code == 404
