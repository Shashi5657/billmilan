"""All configuration in one place, read from backend/.env (like process.env with dotenv)."""

import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).parent.parent
load_dotenv(BACKEND / ".env")

DATABASE_URL = os.getenv("DATABASE_URL") or "postgresql://billmilan:billmilan@127.0.0.1:5434/billmilan"

# US dollars per million tokens (input, output), only to show what the AI would cost without the
# free plan. From the provider's model page, December 2026.
PRICES = {"qwen/qwen3.8-27b": (Decimal("0.80"), Decimal("4.00"))}

PHOTOS_PER_SHOP = 20  # a day
PHOTOS_TOTAL = int(os.getenv("PHOTOS_TOTAL") or 45)  # a day, all shops together: what the free plan can read
BILLS_PER_SHOP = 1000  # stored
PHOTO_DAYS = 60  # then the photo is deleted, and the values stay
GSTR2B_PER_SHOP = 10  # a day
GSTR2B_TOTAL = 60  # a day, all shops together
SIGN_UPS_PER_NETWORK = 5  # a day
WRONG_PASSWORDS = 10  # an hour, for one email address from one network

# A long random text that only the website and the API know. With it, the API answers nobody but the
# website, and can believe the visitor's address that the website passes on.
WEB_SECRET = os.getenv("WEB_SECRET") or ""

SESSION_DAYS = 14
PRODUCTION = os.getenv("PRODUCTION") == "1"  # set it where the site runs on https

# Vercel only runs code while it answers a request, so a worker in the background would be stopped.
# There, the open page asks for the next photo to be read (see /work in api.py).
READS_IN_BACKGROUND = not os.getenv("VERCEL")
