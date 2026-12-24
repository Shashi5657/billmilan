"""Reads GSTR-2B, the government's monthly list of bills that suppliers reported for this shop.

The JSON file from the GST portal groups the bills by supplier. JavaScript version of the idea:
    data.docdata.b2b.flatMap(supplier => supplier.inv.map(bill => toBill(supplier, bill)))
"""

import json
from calendar import monthrange
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .bills import Bill, FileProblem, read_date

# Why the government does not allow the credit, from the "rsn" field.
BLOCKED = {
    "P": "The supplier charged another state's tax, so the credit isn't allowed in your state.",
    "C": "The supplier reported this bill after the last date for claiming the credit.",
}
# Not compared yet. They are counted and shown, so that nobody thinks they were checked.
NOT_CHECKED = {
    "b2ba": "corrected bills", "cdnr": "credit or debit notes", "cdnra": "corrected credit or debit notes",
    "isd": "head office credit", "isda": "corrected head office credit",
    "impg": "imports", "impgsez": "imports from special economic zones",
    "ecom": "online marketplace bills", "ecoma": "corrected online marketplace bills",
}


@dataclass
class Statement:
    shop_gstin: str
    period_end: date
    bills: list[Bill]
    not_checked: Counter = field(default_factory=Counter)


def read_gstr2b(text: str) -> Statement:
    try:
        # Decimal, not float: 0.1 + 0.2 is not exactly 0.3 in float, just like in JavaScript.
        data = json.loads(text, parse_float=Decimal, parse_int=Decimal)["data"]
        period, documents = data["rtnprd"], data["docdata"]
        month, year = int(period[:2]), int(period[2:])
        statement = Statement(data["gstin"], date(year, month, monthrange(year, month)[1]), [])
        for supplier in documents.get("b2b", []):
            for entry in supplier["inv"]:
                if entry.get("rev") == "Y":
                    statement.not_checked["reverse charge bills"] += 1
                else:
                    statement.bills.append(_to_bill(supplier, entry))
        for section, name in NOT_CHECKED.items():
            for group in documents.get(section, []):
                lists = [value for value in group.values() if isinstance(value, list)]
                statement.not_checked[name] += len(lists[0]) if lists else 1
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError):
        raise FileProblem("This isn't a GSTR-2B JSON file from the GST portal.") from None
    return statement


def _to_bill(supplier: dict, entry: dict) -> Bill:
    blocked = ""
    if entry.get("itcavl", "Y") != "Y":
        blocked = BLOCKED.get(entry.get("rsn", ""), "GSTR-2B marks this credit as not available.")
    amounts = {name: Decimal(entry.get(name) or 0) for name in ("cgst", "sgst", "igst", "cess")}
    return Bill(
        supplier["ctin"].upper(), supplier.get("trdnm") or "", str(entry["inum"]).strip(),
        read_date(entry["dt"]), Decimal(entry["txval"]), **amounts, credit_blocked=blocked,
    )
