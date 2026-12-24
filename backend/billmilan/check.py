"""Checks what the AI read. A bill has built-in clues, so code can notice most reading mistakes.

If every check passes, the bill is ready. If not, a person looks at the named fields.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .bills import Bill
from .gstin import is_valid, repair
from .match import ROUNDING
from .vision import PrintedText

DATE_FORMATS = ["%d-%m-%Y", "%d-%m-%y", "%d-%b-%Y", "%d-%b-%y", "%d-%B-%Y", "%d-%B-%y", "%Y-%m-%d"]


@dataclass
class CheckedBill:
    bill: Bill | None  # None if an important value is missing
    problems: dict[str, str] = field(default_factory=dict)  # field name -> what to look at

    @property
    def ready(self) -> bool:
        return self.bill is not None and not self.problems


def printed_date(text: str) -> date | None:
    cleaned = re.sub(r"[\s./,-]+", "-", text.strip())
    for form in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, form).date()
        except ValueError:
            pass
    return None


def printed_money(text: str) -> Decimal | None:
    """₹1,00,000.00 or Rs. 500/- or (-)0.40"""
    cleaned = re.sub(r"(?i)rs\.?|inr|₹|/-|[\s,()]", "", text)
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None


def check(printed: PrintedText, shop_gstin: str, today: date) -> CheckedBill:
    if printed.document != "tax_invoice":
        return CheckedBill(None, {"document": "This doesn't look like a tax invoice, so it has no credit to claim."})
    problems: dict[str, str] = {}

    supplier, buyer = repair(printed.supplier_gstin or ""), repair(printed.buyer_gstin or "")
    if not is_valid(supplier):
        problems["supplier_gstin"] = "Check the supplier's GST number."
    elif supplier == shop_gstin:
        problems["supplier_gstin"] = "This is your own GST number. Is this a bill that you gave to a customer?"
    if not buyer:
        problems["buyer_gstin"] = "Your GST number was not found on this bill. Without it, the credit may be refused."
    elif buyer != shop_gstin:
        problems["buyer_gstin"] = "This bill has another GST number as the buyer."

    number = (printed.bill_number or "").strip()
    if not any(c.isdigit() for c in number):
        problems["bill_number"] = "Check the bill number."

    day = printed_date(printed.bill_date or "")
    if day is None:
        problems["bill_date"] = "Check the date."
    elif day > today + timedelta(days=1) or day < today - timedelta(days=730):
        problems["bill_date"] = "This date is in the future or more than two years ago."

    money = {}
    for name in ("taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"):
        text = getattr(printed, name)
        money[name] = printed_money(text) if text and text.strip(" -") else Decimal(0)
        if money[name] is None or (money[name] < 0 and name != "round_off"):
            problems[name] = "Check this amount."
    if not any(name in problems for name in money):
        problems |= _check_sums(money, same_state=supplier[:2] == shop_gstin[:2] if is_valid(supplier) else None)

    if day is None or not number or any(amount is None for amount in money.values()):
        return CheckedBill(None, problems)
    bill = Bill(supplier, (printed.supplier_name or "").strip(), number, day, money["taxable_value"],
                money["cgst"], money["sgst"], money["igst"], money["cess"])
    return CheckedBill(bill, problems)


def _check_sums(money: dict[str, Decimal], same_state: bool | None) -> dict[str, str]:
    problems = {}
    tax = money["cgst"] + money["sgst"] + money["igst"] + money["cess"]
    if not money["taxable_value"] or not money["total"]:
        problems["total"] = "The price before tax or the final total is missing."
    # The strongest check: one misread digit almost always breaks this sum.
    elif abs(money["taxable_value"] + tax + money["round_off"] - money["total"]) > ROUNDING:
        problems["total"] = "Price, tax and total don't add up. One amount was misread, or the bill has a mistake."
    if not tax:
        problems["tax"] = "No GST was found on this bill."
    elif money["igst"] and (money["cgst"] or money["sgst"]):
        problems["tax"] = "A bill has CGST and SGST, or IGST, but not both."
    elif abs(money["cgst"] - money["sgst"]) > ROUNDING:
        problems["tax"] = "CGST and SGST should be the same amount."
    # None: the supplier's state is unknown, and that is already reported.
    elif same_state is not None and bool(money["igst"]) == same_state:
        problems["tax"] = "Inside your state it's normally CGST and SGST, and IGST from another state. Check the tax."
    return problems
