"""Asks an AI model to copy the text of a bill photo. It copies, it never calculates.

This is the only file that talks to an AI provider. Provider, model and key come from .env.
"""

import base64
import io
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import openai
from dotenv import load_dotenv
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, ValidationError

from .bills import FileProblem

load_dotenv(Path(__file__).parent.parent / ".env")

BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
}
LONGEST_SIDE = 1600  # pixels: enough to read small print, much smaller than a phone photo
Image.MAX_IMAGE_PIXELS = 60_000_000  # a tiny file can claim to be a gigantic picture


class AIProblem(Exception):
    """The AI could not be used. The message is written for the user."""


class AIBusy(AIProblem):
    """The free limit is reached for a moment. Try again after this many seconds."""

    def __init__(self, seconds: float):
        super().__init__(f"The AI's free limit is reached. It continues in {seconds:.0f} seconds.")
        self.seconds = seconds


class PrintedText(BaseModel):
    """What the bill says, as text. None means: not on the bill, or not readable."""

    model_config = ConfigDict(extra="forbid")

    document: Literal["tax_invoice", "other"]
    supplier_name: str | None
    supplier_gstin: str | None
    buyer_gstin: str | None
    bill_number: str | None
    bill_date: str | None
    taxable_value: str | None
    cgst: str | None
    sgst: str | None
    igst: str | None
    cess: str | None
    round_off: str | None
    total: str | None


PROMPT = f"""You copy text from a photo of an Indian purchase bill. Reply only with JSON.

Copy every value exactly as printed, character by character. Never calculate, correct or guess.
Use null for a value that is not on the bill or that you cannot read clearly.

- document: "tax_invoice" for a tax invoice. "other" for anything else, such as a quotation,
  estimate, proforma invoice, delivery challan, receipt, or a picture that is not a bill.
- supplier_*: the company that made the bill, usually at the top.
- buyer_gstin: the GSTIN of the customer, usually under "Bill to" or "Buyer".
- bill_number: the invoice number, not the order, challan, vehicle or e-way bill number.
- taxable_value: the total of all items before tax.
- cgst, sgst, igst, cess: the total amount in rupees of each tax, not the percentage.
- round_off: with its minus sign, if there is one.
- total: the final amount to pay.

JSON schema:
{json.dumps(PrintedText.model_json_schema())}"""


def prepare_photo(photo: bytes) -> bytes:
    """Turn it the right way up, make it smaller, and drop hidden data such as the GPS location."""
    try:
        with Image.open(io.BytesIO(photo), formats=["JPEG", "PNG", "WEBP"]) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
            result = io.BytesIO()
            Image.frombytes("RGB", image.size, image.tobytes()).save(result, "JPEG", quality=88)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise FileProblem("This isn't a photo that can be opened. Use a JPG, PNG or WebP file.") from None
    return result.getvalue()


def read_photo(photo: bytes, wait: Callable[[float], None] = time.sleep) -> PrintedText:
    image = base64.b64encode(prepare_photo(photo)).decode()
    provider, key = os.getenv("LLM_PROVIDER", "groq"), os.getenv("LLM_API_KEY", "")
    if not key:
        raise AIProblem("No API key yet. Put it in backend/.env after LLM_API_KEY=")
    if provider not in BASE_URLS:
        raise AIProblem(f"Unknown LLM_PROVIDER in backend/.env. Use one of: {', '.join(BASE_URLS)}")
    model = os.getenv("LLM_MODEL", "qwen/qwen3.8-27b")
    # Copying needs no thinking, and thinking uses up tokens.
    extra = {"reasoning_effort": "none"} if "qwen3" in model else {}
    client = openai.OpenAI(api_key=key, base_url=BASE_URLS[provider], timeout=60, max_retries=0)

    for attempt in range(4):
        try:
            reply = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": [
                    {"type": "text", "text": PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
                ]}],
                response_format={"type": "json_object"}, temperature=0, max_completion_tokens=1000, **extra,
            )
            return PrintedText.model_validate_json(reply.choices[0].message.content or "")
        except ValidationError:
            continue  # the reply had the wrong shape, so ask again
        except (openai.RateLimitError, openai.InternalServerError, openai.APITimeoutError) as error:
            seconds = _seconds_to_wait(error)
            if seconds > 90 or attempt == 3:
                raise AIProblem("The AI's free limit is used up for now. Please try again later.") from None
            wait(seconds)
        except openai.AuthenticationError:
            raise AIProblem("The AI provider did not accept the key in backend/.env.") from None
        except openai.APIConnectionError:
            raise AIProblem("The AI provider can't be reached. Check the internet connection.") from None
        except openai.APIStatusError as error:
            raise AIProblem(f"The AI provider refused the request (error {error.status_code}).") from None
    raise AIProblem("The AI's answer was not complete. Please try this photo again.")


def _seconds_to_wait(error: openai.APIError) -> float:
    try:
        return float(error.response.headers["retry-after"]) + 1
    except (AttributeError, KeyError, ValueError):
        return 15
