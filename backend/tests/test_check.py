from datetime import date
from decimal import Decimal

import pytest

from billmilan.check import check, printed_date, printed_money
from billmilan.gstin import repair
from billmilan.vision import PrintedText

SHOP = "37EWJXT9430K1Z8"
TODAY = date(2026, 12, 24)
GOOD = PrintedText(
    document="tax_invoice", supplier_name="Sample Motors", supplier_gstin="37BSNXG5802B1ZJ", buyer_gstin=SHOP,
    bill_number="INV-0012", bill_date="5-Nov-2026", taxable_value="85,000.00", cgst="7,650.00", sgst="7,650.00",
    igst=None, cess=None, round_off=None, total="₹ 1,00,300.00",
)


def problems(**changes) -> set[str]:
    return set(check(GOOD.model_copy(update=changes), SHOP, TODAY).problems)


def test_good_bill_is_ready():
    checked = check(GOOD, SHOP, TODAY)
    assert checked.ready
    assert (checked.bill.number, checked.bill.date, checked.bill.taxable, checked.bill.tax) == ("INV-0012", date(2026, 11, 5), 85000, 15300)


@pytest.mark.parametrize("name, value", [
    ("taxable_value", "85,800.00"), ("cgst", "7,850.00"), ("total", "1,00,800.00"), ("total", None), ("taxable_value", None),
])
def test_one_misread_amount_is_noticed(name, value):
    assert "total" in problems(**{name: value})


@pytest.mark.parametrize("changes, field", [
    ({"supplier_gstin": "37BSNXG5802B1ZK"}, "supplier_gstin"),
    ({"supplier_gstin": None}, "supplier_gstin"),
    ({"supplier_gstin": SHOP}, "supplier_gstin"),
    ({"buyer_gstin": None}, "buyer_gstin"),
    ({"buyer_gstin": "37KRTXM4827D1ZP"}, "buyer_gstin"),
    ({"bill_number": None}, "bill_number"),
    ({"bill_number": "Original"}, "bill_number"),
    ({"bill_date": "sometime"}, "bill_date"),
    ({"bill_date": "05-11-2062"}, "bill_date"),
    ({"bill_date": "05-11-2016"}, "bill_date"),
    ({"cgst": "7,65O.0"}, "cgst"),
    ({"cgst": "-7650"}, "cgst"),
    ({"cgst": None, "sgst": None, "igst": "15,300.00"}, "tax"),  # same state, but tax for another state
    ({"igst": "10", "total": "1,00,310"}, "tax"),
    ({"cgst": "8,650.00", "sgst": "6,650.00"}, "tax"),  # adds up, but the halves differ
    ({"cgst": None, "sgst": None, "total": "85,000"}, "tax"),
])
def test_the_right_field_is_named(changes, field):
    assert problems(**changes) == {field}


def test_other_documents_are_never_a_bill():
    checked = check(GOOD.model_copy(update={"document": "other"}), SHOP, TODAY)
    assert checked.bill is None and set(checked.problems) == {"document"}


def test_supplier_from_another_state_charges_igst():
    assert problems(supplier_gstin="36HDWXP6319L1Z1", cgst=None, sgst=None, igst="15,300.00") == set()


def test_round_off_is_part_of_the_sum():
    assert problems(taxable_value="84,997.80", round_off="(-)2.80", total="1,00,295.00") == set()
    assert problems(taxable_value="84,997.80", total="1,00,295.00") == {"total"}


def test_doubtful_bill_keeps_what_was_read_for_the_person_who_checks_it():
    checked = check(GOOD.model_copy(update={"total": "9"}), SHOP, TODAY)
    assert not checked.ready and checked.bill.number == "INV-0012"


@pytest.mark.parametrize("read, right", [
    ("378SNXG58O2B1ZJ", "37BSNXG5802B1ZJ"),  # 8 instead of B, and the letter O instead of zero
    ("37B5NX6S80281ZJ", "37BSNXG5802B1ZJ"),  # five look-alikes at once
    ("37 BSNXG 5802 B1ZJ", "37BSNXG5802B1ZJ"),
    ("37BSNXG5803B1ZJ", "37BSNXG5803B1ZJ"),  # a real mistake stays, and is reported
    ("", ""), ("GSTIN", "GSTIN"),
])
def test_look_alike_characters(read, right):
    assert repair(read) == right


@pytest.mark.parametrize("text", ["05-11-2026", "5/11/26", "05.11.2026", "5-Nov-2026", "05 Nov 26", "5 November 2026", "2026-11-05", " 05 / 11 / 2026 "])
def test_date_styles(text):
    assert printed_date(text) == date(2026, 11, 5)


@pytest.mark.parametrize("text, amount", [("₹1,00,000.00", "100000.00"), ("Rs. 500/-", "500"), ("RS 1 200.50", "1200.50"), ("(-)0.40", "-0.40"), ("NaN", None), ("", None), ("12.3.4", None)])
def test_money_styles(text, amount):
    assert printed_money(text) == (Decimal(amount) if amount else None)
