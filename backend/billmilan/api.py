"""The web API (FastAPI: like Express, but it checks the shape of every request by itself).

It keeps nothing: the browser holds the bills, and sends them again when it needs an answer.
"""

import json
import os
from dataclasses import asdict
from datetime import date
from functools import cache
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .bills import Bill, FileProblem
from .check import CheckedBill, check
from .gstin import is_valid
from .gstr2b import read_gstr2b
from .match import compare
from .vision import AIBusy, AIProblem, PrintedText, read_photo

BACKEND = Path(__file__).parent.parent
MAX_PHOTO = 4_000_000  # bytes. The website makes photos smaller before it sends them.
MAX_BODY = 8_000_000

app = FastAPI(title="BillMilan")


@app.middleware("http")
async def refuse_huge_requests(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "This file is too big."}, 413)
    return await call_next(request)


@app.exception_handler(FileProblem)
def file_problem(_: Request, error: FileProblem):
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(AIProblem)
def ai_problem(_: Request, error: AIProblem):
    if isinstance(error, AIBusy):
        return JSONResponse({"detail": str(error)}, 429, {"Retry-After": f"{error.seconds:.0f}"})
    return JSONResponse({"detail": str(error)}, 503)


# ---------- what goes to the browser ----------

def bill_json(bill: Bill | None) -> dict | None:
    # Money travels as text ("10476.07"), because JavaScript numbers can't hold every amount exactly.
    if bill is None:
        return None
    return {name: value.isoformat() if isinstance(value, date) else str(value)
            for name, value in {**asdict(bill), "tax": bill.tax}.items()}


def checked_json(printed: PrintedText, checked: CheckedBill) -> dict:
    return {"fields": printed.model_dump(), "problems": checked.problems, "usable": checked.bill is not None}


# ---------- requests ----------

class Shop(BaseModel):
    shop_gstin: str = Field(max_length=20)


class OneBill(Shop):
    fields: PrintedText


class Comparison(Shop):
    bills: list[PrintedText] = Field(min_length=1, max_length=1000)
    gstr2b: str = Field(max_length=MAX_BODY)


@app.get("/info")
def info():
    """The website must say who receives the photos."""
    return {"ai_provider": os.getenv("LLM_PROVIDER", "groq")}


@app.post("/shop")
def shop(request: Shop):
    if not is_valid(request.shop_gstin):
        raise HTTPException(422, "This GST number has a mistake. Compare it with your GST certificate.")
    return {"shop_gstin": request.shop_gstin}


@app.post("/photos")
def photo(photo: UploadFile, shop_gstin: Annotated[str, Form(max_length=20)]):
    def tell_the_browser_to_wait(seconds: float):
        raise AIBusy(seconds)

    data = photo.file.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise FileProblem("This photo is bigger than 4 MB.")
    printed = read_photo(data, wait=tell_the_browser_to_wait)
    return checked_json(printed, check(printed, shop_gstin, date.today()))


@app.post("/check")
def check_again(request: OneBill):
    return checked_json(request.fields, check(request.fields, request.shop_gstin, date.today()))


@app.post("/match")
def match(request: Comparison):
    statement = read_gstr2b(request.gstr2b)
    if statement.shop_gstin != request.shop_gstin:
        raise FileProblem(f"This GSTR-2B file belongs to another GST number: {statement.shop_gstin}")
    bills = []
    for printed in request.bills:
        # The browser's own "ready" mark is not trusted: the bill is built again from its text.
        bill = check(printed, request.shop_gstin, date.today()).bill
        if bill is None:
            raise FileProblem(f"Bill {printed.bill_number or 'without a number'} is not complete yet.")
        bills.append(bill)
    return {
        "period_end": statement.period_end.isoformat(),
        "not_checked": statement.not_checked,
        "results": [
            {"status": r.status, "reason": r.reason, "at_risk": str(r.at_risk),
             "bill": bill_json(r.bill), "entry": bill_json(r.entry)}
            for r in compare(bills, statement.bills, statement.period_end)
        ],
    }


# ---------- the sample shop: real AI replies that were saved, so trying it is free ----------

@cache
def sample_photos() -> dict[str, dict]:
    truth = json.loads((BACKEND / "evals/photos.json").read_text("utf-8"))
    replies = json.loads((BACKEND / "evals/replies/qwen_qwen3.8-27b.json").read_text("utf-8"))
    day = date.fromisoformat(truth["today"])
    printed = {name: PrintedText(**reply["printed"]) for name, reply in replies.items()}
    return {name: checked_json(p, check(p, truth["shop"], day)) for name, p in printed.items()}


@app.get("/sample")
def sample():
    gstr2b = (BACKEND / "samples/gstr2b.json").read_text("utf-8")
    return {
        "shop_gstin": json.loads(gstr2b)["data"]["gstin"],
        "photos": [{"name": name, **photo} for name, photo in sample_photos().items()],
        "gstr2b": gstr2b,
    }


@app.get("/sample/photos/{name}")
def sample_photo(name: str):
    if name not in sample_photos():  # only these names, never a path from the visitor
        raise HTTPException(404, "This photo does not exist.")
    return FileResponse(BACKEND / "samples/photos" / name, headers={"Cache-Control": "public, max-age=86400"})
