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

PHOTOS_PER_SHOP = 30  # a day
PHOTOS_TOTAL = int(os.getenv("PHOTOS_TOTAL") or 45)  # a day, all shops together: what the free plan can read
BILLS_PER_SHOP = 1000  # stored
SIGN_UPS_PER_NETWORK = 5  # a day
WRONG_PASSWORDS = 10  # an hour, for one email address from one network

# The header in which YOUR hosting platform puts the visitor's address. A visitor can fake other
# headers, so none is trusted by default: then everybody counts as one network.
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER") or ""

SESSION_DAYS = 14
PRODUCTION = os.getenv("PRODUCTION") == "1"  # set it where the site runs on https
