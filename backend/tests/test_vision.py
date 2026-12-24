"""The AI is replaced by a pretend one, so these tests are free and always give the same result."""

import base64
import io
from types import SimpleNamespace

import httpx2
import openai
import pytest
from PIL import Image

from billmilan import vision
from billmilan.bills import FileProblem, read_shop_bills
from billmilan.cli import read_photos
from tests.test_check import GOOD, SHOP


def photo(size=(60, 80), kind="JPEG", **options) -> bytes:
    file = io.BytesIO()
    Image.new("RGB", size, "white").save(file, kind, **options)
    return file.getvalue()


def failure(error: type, status: int, **headers):
    return error("x", response=httpx2.Response(status, headers=headers, request=httpx2.Request("POST", "http://x")), body=None)


@pytest.fixture
def ai(monkeypatch):
    """A list of replies, given one after the other. Also remembers the requests."""
    replies, requests = [], []

    def create(**request):
        requests.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))],
                               usage=SimpleNamespace(prompt_tokens=2500, completion_tokens=200))

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(openai, "OpenAI", lambda **_: client)
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    return SimpleNamespace(replies=replies, requests=requests)


def test_photo_is_made_smaller_turned_and_loses_its_location(ai):
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn me by 90 degrees", as phones save it
    exif[0x8825] = {1: "N", 2: (17.0, 0.0, 0.0)}  # GPS
    with Image.open(io.BytesIO(vision.prepare_photo(photo((3000, 4000), exif=exif)))) as result:
        assert result.size == (1600, 1200)
        assert not result.getexif()


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7", photo()[:500], photo((20, 20), "GIF")])
def test_other_files_are_refused_before_the_ai_is_asked(ai, data):
    with pytest.raises(FileProblem):
        vision.read_photo(data)
    assert ai.requests == []


def test_reply_becomes_an_object(ai):
    ai.replies.append(GOOD.model_dump_json())
    assert vision.read_photo(photo()) == GOOD
    assert ai.requests[0]["reasoning_effort"] == "none"
    sent = ai.requests[0]["messages"][0]["content"][1]["image_url"]["url"]
    assert base64.b64decode(sent.split(",")[1])[:2] == b"\xff\xd8"  # a JPEG


def test_wrong_shape_is_asked_again(ai):
    ai.replies.extend(["{}", "not json", GOOD.model_dump_json()])
    assert vision.read_photo(photo()) == GOOD
    ai.replies.extend(["{}"] * 4)
    with pytest.raises(vision.AIProblem, match="not complete"):
        vision.read_photo(photo())


def test_waits_as_long_as_the_provider_says(ai):
    ai.replies.extend([failure(openai.RateLimitError, 429, **{"retry-after": "20"}), GOOD.model_dump_json()])
    waits = []
    assert vision.read_photo(photo(), waits.append) == GOOD
    assert waits == [21]


@pytest.mark.parametrize("error, text", [
    (failure(openai.RateLimitError, 429, **{"retry-after": "3000"}), "free limit"),  # the daily limit: don't wait an hour
    (failure(openai.AuthenticationError, 401), "did not accept the key"),
    (failure(openai.BadRequestError, 400), "error 400"),
])
def test_other_errors_are_explained(ai, error, text):
    ai.replies.append(error)
    with pytest.raises(vision.AIProblem, match=text):
        vision.read_photo(photo(), lambda _: pytest.fail("must not wait"))


def test_no_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(vision.AIProblem, match="No API key"):
        vision.read_photo(photo())


def test_bills_already_read_are_saved_when_the_limit_is_reached(ai, tmp_path, capsys):
    for i in range(4):
        (tmp_path / f"{i}.jpg").write_bytes(photo((30, 40)))
    doubtful = GOOD.model_copy(update={"total": "1"})
    ai.replies.extend([GOOD.model_dump_json(), doubtful.model_dump_json(),
                       GOOD.model_copy(update={"bill_number": "=1+1", "cess": "5", "total": "1,00,305"}).model_dump_json(),
                       failure(openai.RateLimitError, 429, **{"retry-after": "3000"})])
    save = tmp_path / "bills.csv"
    with pytest.raises(vision.AIProblem):
        read_photos([str(tmp_path / "*.jpg")], SHOP, save)
    assert [(b.number, b.tax) for b in read_shop_bills(save.read_text("utf-8"))] == [("INV-0012", 15300), ("=1+1", 15305)]
    assert "NOT in the file" in capsys.readouterr().out
    with pytest.raises(FileProblem, match="already exists"):
        read_photos([str(tmp_path / "*.jpg")], SHOP, save)
