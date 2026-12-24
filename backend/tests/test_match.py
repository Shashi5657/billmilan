import random
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from billmilan.bills import Bill, read_shop_bills
from billmilan.gstin import check_character
from billmilan.gstr2b import read_gstr2b
from billmilan.match import Status, compare

SAMPLES = Path(__file__).parent.parent / "samples"
NOVEMBER = date(2026, 11, 30)
BILL = Bill("37KRTXM4827D1ZP", "Example Pipes", "INV-0012", date(2026, 11, 5), Decimal(1000), Decimal(90), Decimal(90))


def only(bill, entry):
    result, = compare([bill], [entry], NOVEMBER)
    return result


def statuses(bills, entries):
    return sorted(r.status for r in compare(bills, entries, NOVEMBER))


def test_sample_shop():
    bills = read_shop_bills((SAMPLES / "shop-bills.csv").read_text(encoding="utf-8"))
    results = compare(bills, read_gstr2b((SAMPLES / "gstr2b.json").read_text(encoding="utf-8")).bills, NOVEMBER)
    found = sorted((r.status, (r.bill or r.entry).number, int(r.at_risk)) for r in results)
    assert found == sorted([
        (Status.MATCHED, "EP/26-27/0412", 0), (Status.MATCHED, "DH1187", 0), (Status.MATCHED, "TC-773", 0),
        (Status.PROBABLY_SAME, "INV-0012", 0), (Status.PROBABLY_SAME, "2391", 0),
        (Status.AMOUNTS_DIFFER, "EP/26-27/0455", 3240), (Status.NOT_REPORTED, "INV-0019", 7650),
        (Status.NOT_DUE_YET, "INV-0027", 0), (Status.DUPLICATE, "EP/26-27/0412", 0), (Status.NO_BILL, "2402", 0),
    ])


def test_one_rupee_of_rounding_is_fine_but_more_is_not():
    assert only(BILL, replace(BILL, cgst=Decimal("90.99"))).status is Status.MATCHED
    assert only(BILL, replace(BILL, cgst=Decimal("91.01"))).status is Status.AMOUNTS_DIFFER


def test_only_missing_tax_is_at_risk():
    assert only(BILL, replace(BILL, cgst=Decimal(50), sgst=Decimal(50))).at_risk == 80
    assert only(BILL, replace(BILL, cgst=Decimal(500))).at_risk == 0  # the list has more, not less


def test_wrong_kind_of_tax_is_noticed():
    result = only(BILL, replace(BILL, cgst=Decimal(0), sgst=Decimal(0), igst=Decimal(180)))
    assert (result.status, result.at_risk) == (Status.AMOUNTS_DIFFER, 180)


@pytest.mark.parametrize("number", ["INV12", "inv/12", "INV 0012", "INV-0021", "INV-012", "INV-0013"])
def test_number_written_differently_must_be_confirmed(number):
    assert only(BILL, replace(BILL, number=number)).status is Status.PROBABLY_SAME


def test_same_price_again_is_not_the_same_bill():
    # The shop buys the same motor every week for the same price.
    other_day = replace(BILL, number="INV-0013", date=date(2026, 11, 12))
    assert statuses([BILL], [other_day]) == [Status.NO_BILL, Status.NOT_REPORTED]
    other_number = replace(BILL, number="INV-0934")
    assert statuses([BILL], [other_number]) == [Status.NO_BILL, Status.NOT_REPORTED]


def test_separators_keep_different_numbers_apart():
    assert statuses([replace(BILL, number="A/1/23")], [replace(BILL, number="A/12/3", date=date(2026, 11, 6))]) == [Status.NO_BILL, Status.NOT_REPORTED]


def test_same_number_from_last_financial_year_is_another_bill():
    assert statuses([BILL], [replace(BILL, date=date(2026, 3, 5))]) == [Status.NO_BILL, Status.NOT_REPORTED]


def test_supplier_reported_under_another_gst_number():
    result = only(BILL, replace(BILL, supplier_gstin="37BSNXG5802B1ZJ"))
    assert result.status is Status.PROBABLY_SAME and "GST number" in result.reason


def test_mistake_in_the_gst_number_is_named_first():
    result, = compare([replace(BILL, supplier_gstin="37KRTXM4827D1Z7")], [], NOVEMBER)
    assert "has a mistake" in result.reason


def test_blocked_credit_is_at_risk_even_if_everything_matches():
    result = only(BILL, replace(BILL, credit_blocked="Too late."))
    assert (result.status, result.reason, result.at_risk) == (Status.CREDIT_BLOCKED, "Too late.", 180)


def test_loose_rule_never_steals_an_exact_partner():
    near = replace(BILL, number="INV-0013")
    results = compare([BILL, near], [near, BILL], NOVEMBER)
    assert all(r.status is Status.MATCHED and r.bill.number == r.entry.number for r in results)


def test_entered_twice_counts_once():
    assert statuses([BILL, replace(BILL, number="INV12")], [BILL]) == [Status.DUPLICATE, Status.MATCHED]
    # Same number but another amount: still shown, never silently added to the total.
    assert statuses([BILL, replace(BILL, taxable=Decimal(9))], [BILL]) == [Status.DUPLICATE, Status.MATCHED]


@pytest.mark.parametrize("seed", range(20))
def test_random_shop_with_known_answers(seed):
    """300 bills with few suppliers and repeating prices, damaged on purpose in known ways."""
    rng = random.Random(seed)
    gstins = [g + check_character(g) for g in (f"37{c * 5}0000{c}1Z" for c in "ABCDEF")]
    bills, entries, expected = [], [], {}
    for i in range(300):
        price = Decimal(rng.choice([4500, 8500, 12000, 39000]))
        half = price * 9 / 100
        # Steps of 37, so two real numbers never differ by only one typing mistake.
        number = f"INV-{1000 + i * 37:05}"
        bill = Bill(rng.choice(gstins), "Shop", number, date(2026, 11, 1) + timedelta(rng.randrange(30)), price, half, half)
        kind = rng.choices(["same", "spelling", "amount", "missing", "no bill", "later"], [70, 8, 6, 8, 4, 4])[0]
        if kind == "later":
            bill = replace(bill, date=date(2026, 12, 3))
        if kind != "no bill":
            bills.append(bill)
        if kind in ("same", "no bill"):
            entries.append(bill)
        elif kind == "spelling":
            entries.append(replace(bill, number=number.replace("INV-", "inv/00")))
        elif kind == "amount":
            entries.append(replace(bill, taxable=price - 900, cgst=half - 81, sgst=half - 81))
        expected[number] = {
            "same": (Status.MATCHED, 0), "spelling": (Status.PROBABLY_SAME, 0), "amount": (Status.AMOUNTS_DIFFER, 162),
            "missing": (Status.NOT_REPORTED, half * 2), "no bill": (Status.NO_BILL, 0), "later": (Status.NOT_DUE_YET, 0),
        }[kind]
    rng.shuffle(entries)
    found = {(r.bill or r.entry).number: (r.status, r.at_risk) for r in compare(bills, entries, NOVEMBER)}
    assert found == expected
