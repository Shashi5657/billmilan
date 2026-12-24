"""The web API (FastAPI: like Express, but it checks the shape of every request by itself)."""

import json
import os
import secrets
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from functools import cache
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, EmailStr, Field, field_validator

from . import accounts, limits, photo_queue, settings, shop_bills
from .bills import Bill, FileProblem
from .check import CheckedBill, check
from .db import create_tables, delete_old
from .gstr2b import Statement
from .match import compare
from .numbers import numbers
from .settings import BACKEND
from .vision import PrintedText

MAX_PHOTO = 4_000_000  # bytes. The website makes photos smaller before it sends them.
MAX_BODY = 4_400_000  # Vercel refuses more than 4.5 MB
MAX_GSTR2B = 1_000_000  # about 2,000 bills


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.PRODUCTION and not settings.WEB_SECRET:
        raise RuntimeError("Set WEB_SECRET. Without it, anybody can use the API directly.")
    create_tables()
    delete_old()
    stop = threading.Event()
    if settings.READS_IN_BACKGROUND:
        threading.Thread(target=photo_queue.work, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="BillMilan", lifespan=lifespan)


@app.middleware("http")
async def only_the_website(request: Request, call_next):
    secret = request.headers.get("x-web-secret", "")
    if settings.WEB_SECRET and not secrets.compare_digest(secret.encode(), settings.WEB_SECRET.encode()):
        return JSONResponse({"detail": "Please use the website."}, 403)
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "This file is too big."}, 413)
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "private, no-store")  # bills are nobody else's business
    return response


# ---------- errors: one place decides the status code of each kind ----------

def answer_with(status: int):
    return lambda _, error: JSONResponse({"detail": str(error)}, status)


app.add_exception_handler(FileProblem, answer_with(422))
app.add_exception_handler(accounts.AccountProblem, answer_with(400))
app.add_exception_handler(limits.LimitReached, answer_with(429))
app.add_exception_handler(shop_bills.NotFound, lambda *_: JSONResponse({"detail": "This bill was not found."}, 404))


# ---------- who is asking (Depends is like middleware for one route) ----------

COOKIE = "bm_session"


def network(request: Request) -> str:
    # Only the website knows the secret, so only then this header can be believed.
    address = request.headers.get("x-visitor-address", "") if settings.WEB_SECRET else ""
    return address or "everybody"


def signed_in(bm_session: Annotated[str | None, Cookie()] = None) -> dict:
    user = accounts.user_of_session(bm_session)
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def shop_owner(user: Annotated[dict, Depends(signed_in)]) -> dict:
    if user["shop_id"] is None:
        raise HTTPException(409, "Add your shop first.")
    return user


def admin(user: Annotated[dict, Depends(signed_in)]) -> dict:
    if not user["is_admin"]:
        raise HTTPException(404, "Not Found")  # don't tell others that this page exists
    return user


def first_of_month(month: str) -> date:
    try:
        year, number = month.split("-")
        return date(int(year), int(number), 1)
    except ValueError:
        raise HTTPException(404, "This month does not exist.") from None


Network = Annotated[str, Depends(network)]
User = Annotated[dict, Depends(signed_in)]
Owner = Annotated[dict, Depends(shop_owner)]
Month = Annotated[date, Depends(first_of_month)]


# ---------- what goes to the browser ----------

def bill_json(bill: Bill | None) -> dict | None:
    # Money travels as text ("10476.07"), because JavaScript numbers can't hold every amount exactly.
    if bill is None:
        return None
    return {name: value.isoformat() if isinstance(value, date) else str(value)
            for name, value in {**asdict(bill), "tax": bill.tax}.items()}


def checked_json(printed: PrintedText, checked: CheckedBill) -> dict:
    return {"fields": printed.model_dump(), "problems": checked.problems, "usable": checked.bill is not None}


def item_json(row: dict, shop_gstin: str) -> dict:
    """One saved bill. The checks run every time it is shown, so their result can't be out of date."""
    item = {name: row[name] for name in ("id", "label", "state", "error", "kept", "has_photo", "wait_seconds")}
    if row["state"] == "read":
        printed = PrintedText(**row["fields"])
        item["checked"] = checked_json(printed, check(printed, shop_gstin, date.today()))
    return item


def entry_key(entry: Bill) -> str:
    return f"{entry.supplier_gstin}|{entry.number}|{entry.date}"


def report_json(bills: list[tuple[Bill, dict]], statement: Statement) -> dict:
    """bills: each with what was saved about it (its id and the person's answer), if anything."""
    saved = {id(bill): row for bill, row in bills}
    results = []
    for r in compare([bill for bill, _ in bills], statement.bills, statement.period_end):
        row = saved.get(id(r.bill), {})
        # An answer counts only for the bill in GSTR-2B that the person saw when answering.
        answer = row.get("answer") if r.entry and row.get("answer_for") == entry_key(r.entry) else None
        results.append({
            "status": r.status, "reason": r.reason, "at_risk": str(r.at_risk), "bill": bill_json(r.bill),
            "entry": bill_json(r.entry), "bill_id": row.get("id"), "answer": answer,
            "entry_key": entry_key(r.entry) if r.entry else None,
        })
    return {"period_end": statement.period_end.isoformat(), "not_checked": statement.not_checked, "results": results}


def usable_bill(printed: PrintedText, shop_gstin: str, kept: bool = True) -> Bill:
    """The browser's own "ready" mark is not trusted: the bill is built again from its text."""
    checked = check(printed, shop_gstin, date.today())
    if checked.bill is None or (checked.problems and not kept):
        raise FileProblem(f"Bill {printed.bill_number or 'without a number'} is not finished yet.")
    return checked.bill


# ---------- accounts ----------

class Login(BaseModel):
    email: EmailStr = Field(max_length=200)
    password: str = Field(max_length=200)


class NewAccount(Login):
    password: str = Field(min_length=10, max_length=200)


class Password(BaseModel):
    password: str = Field(max_length=200)


class Shop(BaseModel):
    gstin: str = Field(max_length=20)
    name: str = Field(max_length=80)


def give_cookie(response: Response, user_id: UUID) -> None:
    # httponly: scripts on the page can't read it. samesite: other websites can't use it.
    response.set_cookie(COOKIE, accounts.start_session(user_id), max_age=settings.SESSION_DAYS * 86400,
                        httponly=True, samesite="lax", secure=settings.PRODUCTION)


@app.post("/sign-up", status_code=204)
def sign_up(new: NewAccount, response: Response, network: Network):
    give_cookie(response, accounts.sign_up(new.email, new.password, network))


@app.post("/sign-in", status_code=204)
def sign_in(login: Login, response: Response, network: Network):
    give_cookie(response, accounts.sign_in(login.email, login.password, network))


@app.post("/sign-out", status_code=204)
def sign_out(response: Response, bm_session: Annotated[str | None, Cookie()] = None):
    if bm_session:
        accounts.end_session(bm_session)
    response.delete_cookie(COOKIE)


@app.get("/me")
def me(user: User):
    shop = {"gstin": user["gstin"], "name": user["shop_name"]} if user["shop_id"] else None
    return {"email": user["email"], "is_admin": user["is_admin"], "shop": shop,
            "ai_provider": os.getenv("LLM_PROVIDER", "groq"), "reads_in_background": settings.READS_IN_BACKGROUND}


@app.put("/shop", status_code=204)
def save_shop(shop: Shop, user: User):
    accounts.save_shop(user["id"], shop.gstin, shop.name)


@app.post("/delete-account", status_code=204)
def delete_account(request: Password, response: Response, user: User):
    accounts.delete_account(user["id"], request.password)
    response.delete_cookie(COOKIE)


# ---------- the saved bills of a shop ----------

class BillFields(PrintedText):
    """What a person sends. The AI's own replies are short already."""

    @field_validator("*")
    @classmethod
    def short(cls, value):
        if value and len(value) > 120:
            raise ValueError("too long")
        return value


class Answer(BaseModel):
    answer: Literal["same", "different"]
    entry_key: str = Field(max_length=300)


class Gstr2bFile(BaseModel):
    name: str = Field(max_length=200)
    content: str


def photo_limits(owner: dict) -> dict[str, int]:
    return {f"photos:{owner['shop_id']}": settings.PHOTOS_PER_SHOP, "photos": settings.PHOTOS_TOTAL}


NO_PHOTOS_LEFT = "Today's free photos are used up. Continue tomorrow, or type the bill by hand."


@app.get("/months/{month}")
def month_page(month: Month, owner: Owner):
    return {
        "bills": [item_json(row, owner["gstin"]) for row in shop_bills.bills_of(owner["shop_id"], month)],
        "gstr2b": shop_bills.statement_of(owner["shop_id"], month, "name"),
    }


@app.post("/months/{month}/photos", status_code=201)
def add_photo(month: Month, photo: UploadFile, owner: Owner):
    data = photo.file.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise FileProblem("This photo is bigger than 4 MB.")
    limits.use(photo_limits(owner), NO_PHOTOS_LEFT)
    try:
        row = shop_bills.add_photo(owner["shop_id"], month, (photo.filename or "Photo")[:120], data)
    except FileProblem:
        limits.give_back(list(photo_limits(owner)))
        raise
    return item_json(row, owner["gstin"])


@app.post("/months/{month}/bills", status_code=201)
def add_typed(month: Month, fields: BillFields, owner: Owner):
    return item_json(shop_bills.add_typed(owner["shop_id"], month, fields), owner["gstin"])


@app.put("/bills/{bill_id}")
def correct(bill_id: UUID, fields: BillFields, owner: Owner):
    return item_json(shop_bills.correct(owner["shop_id"], bill_id, fields), owner["gstin"])


@app.post("/bills/{bill_id}/keep")
def keep(bill_id: UUID, owner: Owner):
    row = shop_bills.one(owner["shop_id"], bill_id)
    if row["state"] != "read":
        raise FileProblem("This bill has not been read yet.")
    usable_bill(PrintedText(**row["fields"]), owner["gstin"])
    return item_json(shop_bills.change(owner["shop_id"], bill_id, kept=True), owner["gstin"])


@app.post("/bills/{bill_id}/read-again", status_code=204)
def read_again(bill_id: UUID, owner: Owner):
    limits.use(photo_limits(owner), NO_PHOTOS_LEFT)
    try:
        shop_bills.read_again(owner["shop_id"], bill_id)
    except shop_bills.NotFound:
        limits.give_back(list(photo_limits(owner)))
        raise


@app.post("/work", dependencies=[Depends(shop_owner)])
def work():
    """Reads the next photo in the queue, of any shop, when there is no worker in the background."""
    return {"found": not settings.READS_IN_BACKGROUND and photo_queue.read_one()}


@app.post("/bills/{bill_id}/answer", status_code=204)
def answer(bill_id: UUID, request: Answer, owner: Owner):
    shop_bills.change(owner["shop_id"], bill_id, answer=request.answer, answer_for=request.entry_key)


@app.delete("/bills/{bill_id}", status_code=204)
def remove(bill_id: UUID, owner: Owner):
    shop_bills.remove(owner["shop_id"], bill_id)


@app.get("/bills/{bill_id}/photo")
def bill_photo(bill_id: UUID, owner: Owner):
    photo = shop_bills.one(owner["shop_id"], bill_id, "photo")["photo"]
    if photo is None:
        raise shop_bills.NotFound
    return Response(photo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@app.put("/months/{month}/gstr2b", status_code=204)
def save_gstr2b(month: Month, file: Gstr2bFile, owner: Owner):
    if len(file.content) > MAX_GSTR2B:
        raise FileProblem("This GSTR-2B file is bigger than 1 MB. BillMilan is made for small shops.")
    limits.use({f"gstr2b:{owner['shop_id']}": settings.GSTR2B_PER_SHOP, "gstr2b": settings.GSTR2B_TOTAL},
               "Too many GSTR-2B files today. Please try again tomorrow.")
    shop_bills.save_statement(owner["shop_id"], owner["gstin"], month, file.name, file.content)


@app.get("/months/{month}/report")
def report(month: Month, owner: Owner):
    content = shop_bills.statement_of(owner["shop_id"], month, "content")
    if content is None:
        raise FileProblem("Add your GSTR-2B file first.")
    bills = []
    for row in shop_bills.bills_of(owner["shop_id"], month):
        # A bill that is silently left out would hide money, so every bill must be finished.
        if row["state"] != "read":
            raise FileProblem("Some photos are not read yet.")
        bills.append((usable_bill(PrintedText(**row["fields"]), owner["gstin"], row["kept"]), row))
    return report_json(bills, shop_bills.read_statement(content, owner["gstin"]))


# ---------- the numbers page ----------

@app.get("/numbers", dependencies=[Depends(admin)])
def numbers_page():
    return {**numbers(), "photos_today": limits.used("photos"), "photos_limit": settings.PHOTOS_TOTAL}


# ---------- the sample shop: real AI replies that were saved, so it is free and needs no account ----------

class SampleBill(BaseModel):
    fields: BillFields


class SampleBills(BaseModel):
    bills: list[BillFields] = Field(min_length=1, max_length=50)


def sample_file(name: str) -> str:
    return (BACKEND / name).read_text("utf-8")


@cache
def sample_statement() -> Statement:
    gstr2b = sample_file("samples/gstr2b.json")
    return shop_bills.read_statement(gstr2b, json.loads(gstr2b)["data"]["gstin"])


@cache
def sample_photos() -> dict[str, dict]:
    day = date.fromisoformat(json.loads(sample_file("evals/photos.json"))["today"])
    replies = json.loads(sample_file("evals/replies/qwen_qwen3.8-27b.json"))
    printed = {name: PrintedText(**reply["printed"]) for name, reply in replies.items()}
    return {name: checked_json(p, check(p, sample_statement().shop_gstin, day)) for name, p in printed.items()}


@app.get("/sample")
def sample():
    return {"shop_gstin": sample_statement().shop_gstin,
            "photos": [{"name": name, **photo} for name, photo in sample_photos().items()]}


@app.get("/sample/photos/{name}")
def sample_photo(name: str):
    if name not in sample_photos():  # only these names, never a path from the visitor
        raise HTTPException(404, "This photo does not exist.")
    return FileResponse(BACKEND / "samples/photos" / name, headers={"Cache-Control": "public, max-age=86400"})


@app.post("/sample/check")
def sample_check(request: SampleBill):
    return checked_json(request.fields, check(request.fields, sample_statement().shop_gstin, date.today()))


@app.post("/sample/report")
def sample_report(request: SampleBills):
    shop = sample_statement().shop_gstin
    return report_json([(usable_bill(printed, shop), {}) for printed in request.bills], sample_statement())
