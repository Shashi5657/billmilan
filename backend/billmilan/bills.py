"""One purchase bill, and reading the shop's own list of bills from a CSV file."""

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


class FileProblem(Exception):
    """The file can't be used. The message is written for the shop owner."""


@dataclass(frozen=True)
class Bill:
    supplier_gstin: str
    supplier_name: str
    number: str
    date: date
    taxable: Decimal
    # A supplier in the same state charges CGST + SGST. One in another state charges IGST.
    cgst: Decimal = Decimal(0)
    sgst: Decimal = Decimal(0)
    igst: Decimal = Decimal(0)
    cess: Decimal = Decimal(0)
    credit_blocked: str = ""  # only in the government's list: why it does not allow the credit

    @property
    def tax(self) -> Decimal:
        return self.cgst + self.sgst + self.igst + self.cess


def read_date(text: str) -> date:
    return datetime.strptime(text.strip().replace("/", "-"), "%d-%m-%Y").date()


def read_money(text: str) -> Decimal:
    amount = Decimal(text.replace("₹", "").replace(",", "").strip() or "0")
    if not amount.is_finite() or amount < 0:
        raise InvalidOperation
    return amount


COLUMNS = ["supplier_gstin", "supplier_name", "bill_no", "date", "taxable_value", "cgst", "sgst", "igst"]
OPTIONAL = "cess"  # an extra tax that only a few goods have


def read_shop_bills(text: str) -> list[Bill]:
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))  # Excel adds that invisible first character
    if missing := [c for c in COLUMNS if c not in (rows.fieldnames or [])]:
        raise FileProblem(f"These columns are missing: {', '.join(missing)}")

    bills, problems = [], []
    for row in rows:
        row = {name: row.get(name) or "" for name in [*COLUMNS, OPTIONAL]}
        if not any(value.strip() for value in row.values()):
            continue
        what = "bill number"
        try:
            if not (number := row["bill_no"].strip()):
                raise ValueError
            what = "date (use DD-MM-YYYY)"
            day = read_date(row["date"])
            amounts = []
            for what in ("taxable_value", "cgst", "sgst", "igst", OPTIONAL):
                amounts.append(read_money(row[what]))
        except (ValueError, InvalidOperation):
            problems.append(f"line {rows.line_num}: check the {what}")
            continue
        gstin = "".join(row["supplier_gstin"].split()).upper()
        bills.append(Bill(gstin, row["supplier_name"].strip(), number, day, *amounts))
    if problems:
        # A bill that is silently left out would hide money, so stop and list every problem.
        raise FileProblem("Some bills can't be read. " + "; ".join(problems))
    return bills
