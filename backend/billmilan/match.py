"""Compares the shop's bills with the government's list. Only rules, no AI.

The rules go from strict to loose. Every pair that is found is taken out before the next rule
runs, so a loose rule can never steal a bill that has an exact partner.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from enum import StrEnum
from functools import lru_cache

from .bills import Bill
from .gstin import is_valid

ROUNDING = Decimal(1)  # rupee: two billing programs may round the same tax differently
AMOUNTS = ("taxable", "cgst", "sgst", "igst", "cess")


class Status(StrEnum):
    MATCHED = "Matched"
    PROBABLY_SAME = "Probably the same bill"
    AMOUNTS_DIFFER = "Amounts differ"
    NOT_REPORTED = "Not reported"
    CREDIT_BLOCKED = "Credit not allowed"
    NOT_DUE_YET = "Not due yet"
    DUPLICATE = "Entered twice"
    NO_BILL = "No bill found"


@dataclass(frozen=True)
class Result:
    status: Status
    bill: Bill | None  # from the shop
    entry: Bill | None  # from the government's list
    reason: str = ""
    at_risk: Decimal = Decimal(0)


# ---------- small questions about two bills ----------

# lru_cache remembers earlier answers (like useMemo): the same numbers are compared many times.
@lru_cache(10_000)
def _exact(number: str) -> str:
    return "".join(number.split()).upper()


@lru_cache(10_000)
def _parts(number: str) -> list[str]:
    """INV-0012, inv/12 and INV 12 all become ["INV", "12"]."""
    return [p.lstrip("0") or "0" for p in re.findall(r"[A-Z]+|\d+", number.upper())]


def _financial_year(day: date) -> int:
    return day.year if day.month >= 4 else day.year - 1  # April to March


def _same_supplier(a: Bill, b: Bill) -> bool:
    return a.supplier_gstin == b.supplier_gstin


def _same_number(a: Bill, b: Bill) -> bool:
    # Suppliers start again from 1 every financial year, so the year is part of the number.
    return _exact(a.number) == _exact(b.number) and _financial_year(a.date) == _financial_year(b.date)


def _same_parts(a: Bill, b: Bill) -> bool:
    return _parts(a.number) == _parts(b.number) and _financial_year(a.date) == _financial_year(b.date)


def _same_amounts(a: Bill, b: Bill) -> bool:
    return all(abs(getattr(a, name) - getattr(b, name)) <= ROUNDING for name in AMOUNTS)


def _likeness(a: Bill, b: Bill) -> float:
    return SequenceMatcher(None, _exact(a.number), _exact(b.number)).ratio()


def _one_typing_mistake(a: Bill, b: Bill) -> bool:
    """One character wrong, missing or extra, or two neighbours swapped."""
    x, y = sorted((_exact(a.number), _exact(b.number)), key=len)
    if len(x) < 3 or len(y) - len(x) > 1:
        return False
    if len(x) != len(y):
        return any(y[:i] + y[i + 1:] == x for i in range(len(y)))
    wrong = [i for i in range(len(x)) if x[i] != y[i]]
    swapped = len(wrong) == 2 and wrong[1] == wrong[0] + 1 and x[wrong[0]] + x[wrong[1]] == y[wrong[1]] + y[wrong[0]]
    return len(wrong) == 1 or swapped


# ---------- the rules, strict to loose ----------

# The first value names what both bills must share. Bills are grouped by it, so each bill is only
# compared with a few others and not with the whole list (like a Map from supplier to bills).
RULES = [
    ("supplier_gstin", Status.MATCHED, "",
     lambda a, b: _same_number(a, b) and _same_amounts(a, b)),
    ("supplier_gstin", Status.AMOUNTS_DIFFER, "",
     lambda a, b: _same_number(a, b)),
    ("supplier_gstin", Status.PROBABLY_SAME, "The bill number is written differently.",
     lambda a, b: _same_parts(a, b) and _same_amounts(a, b)),
    # A shop may buy the same thing for the same price again and again, so the same amount
    # is not enough: the date must also be the same, and the number almost the same.
    ("supplier_gstin", Status.PROBABLY_SAME, "The bill number has a small difference.",
     lambda a, b: _same_amounts(a, b) and a.date == b.date and _one_typing_mistake(a, b)),
    ("date", Status.PROBABLY_SAME, "The supplier's GST number is different.",
     lambda a, b: _same_parts(a, b) and _same_amounts(a, b)),
    ("supplier_gstin", Status.AMOUNTS_DIFFER, "The bill number is also written differently.",
     lambda a, b: _same_parts(a, b)),
]


def compare(bills: list[Bill], entries: list[Bill], period_end: date) -> list[Result]:
    bills, results = _without_duplicates(bills)
    entries = list(entries)

    for shared, status, reason, rule in RULES:
        groups = defaultdict(list)
        for entry in entries:
            groups[getattr(entry, shared)].append(entry)
        pairs = [(a, b) for a in bills for b in groups[getattr(a, shared)] if rule(a, b)]
        # If one bill fits several entries, the most similar numbers go first.
        for bill, entry in sorted(pairs, key=lambda pair: -_likeness(*pair)):
            if _contains(bills, bill) and _contains(entries, entry):
                _remove(bills, bill)
                _remove(entries, entry)
                results.append(_pair_result(status, bill, entry, reason))

    for bill in bills:
        if bill.date > period_end:
            results.append(Result(Status.NOT_DUE_YET, bill, None, "This bill belongs to a later month."))
            continue
        reason = "The supplier may have forgotten it, or reported it under another GST number."
        if not is_valid(bill.supplier_gstin):
            reason = "The supplier's GST number on this bill has a mistake. Check it first."
        results.append(Result(Status.NOT_REPORTED, bill, None, reason, at_risk=bill.tax))
    for entry in entries:
        results.append(Result(Status.NO_BILL, None, entry, "Look for this bill. If you never bought this, tell your accountant."))
    return results


def _without_duplicates(bills: list[Bill]) -> tuple[list[Bill], list[Result]]:
    kept, duplicates = [], []
    for bill in bills:
        if any(_same_supplier(bill, k) and (_same_number(bill, k) or (_same_parts(bill, k) and _same_amounts(bill, k)))
               for k in kept):
            duplicates.append(Result(Status.DUPLICATE, bill, None, "This bill is already in your list."))
        else:
            kept.append(bill)
    return kept, duplicates


def _pair_result(status: Status, bill: Bill, entry: Bill, reason: str) -> Result:
    if entry.credit_blocked:
        return Result(Status.CREDIT_BLOCKED, bill, entry, entry.credit_blocked, at_risk=bill.tax)
    if status is Status.AMOUNTS_DIFFER:
        differences = [
            f"{name.upper() if name != 'taxable' else 'Price before tax'}: bill {getattr(bill, name)}, GSTR-2B {getattr(entry, name)}"
            for name in AMOUNTS if abs(getattr(bill, name) - getattr(entry, name)) > ROUNDING
        ]
        # Only tax that the government's list does not have is at risk, never a negative amount.
        missing = sum((max(getattr(bill, t) - getattr(entry, t), Decimal(0)) for t in AMOUNTS[1:]), Decimal(0))
        return Result(status, bill, entry, "; ".join(differences) + (f". {reason}" if reason else ""), at_risk=missing)
    if bill.date != entry.date and not reason:
        reason = f"The date is {entry.date:%d-%m-%Y} in GSTR-2B."
    return Result(status, bill, entry, reason)


# Two bills can have exactly the same contents, so compare by identity (like === on objects).
def _contains(items: list[Bill], item: Bill) -> bool:
    return any(i is item for i in items)


def _remove(items: list[Bill], item: Bill) -> None:
    items[:] = [i for i in items if i is not item]
