import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from billmilan.bills import COLUMNS, FileProblem, read_shop_bills
from billmilan.cli import rupees
from billmilan.gstin import is_valid
from billmilan.gstr2b import read_gstr2b

SAMPLES = Path(__file__).parent.parent / "samples"
HEADER = ",".join(COLUMNS) + "\n"


@pytest.mark.parametrize("gstin, valid", [
    ("27AAPFU0939F1ZV", True), ("06AAGCH6000C1Z9", True),
    ("27AAPFU0939F1ZW", False),  # wrong last character
    ("27AAPFU0993F1ZV", False),  # two digits swapped
    ("27AAPFU0939F1Z", False), ("", False), ("27aapfu0939f1zv", False),
])
def test_gst_number(gstin, valid):
    assert is_valid(gstin) is valid


def test_money_with_symbols_and_excel_file_start():
    bill, = read_shop_bills("\ufeff" + HEADER + '37krtxm4827d1zp ,Pipes, A-1 ,3/11/2026,"₹1,00,000.50","9,000",9000,\n,,,,,,,\n')
    assert (bill.supplier_gstin, bill.number, bill.date) == ("37KRTXM4827D1ZP", "A-1", date(2026, 11, 3))
    assert (bill.taxable, bill.tax) == (Decimal("100000.50"), Decimal(18000))


def test_every_unreadable_bill_is_named():
    with pytest.raises(FileProblem) as problem:
        read_shop_bills(HEADER + "g,n,A1,2026-11-03,1,1,1,0\ng,n,,03-11-2026,1,1,1,0\ng,n,A3,03-11-2026,1,abc,1,0\ng,n,A4,03-11-2026,-5,1,1,0\n")
    for text in ("line 2: check the date", "line 3: check the bill number", "line 4: check the cgst", "line 5: check the taxable_value"):
        assert text in str(problem.value)


def test_missing_column():
    with pytest.raises(FileProblem, match="igst"):
        read_shop_bills("supplier_gstin,supplier_name,bill_no,date,taxable_value,cgst,sgst\n")


def test_gstr2b_sample():
    statement = read_gstr2b((SAMPLES / "gstr2b.json").read_text(encoding="utf-8"))
    assert (statement.shop_gstin, statement.period_end) == ("37EWJXT9430K1Z8", date(2026, 11, 30))
    assert len(statement.bills) == 7
    assert statement.bills[3].igst == Decimal("10476.07")  # exact, not 10476.069999
    assert statement.not_checked == {"credit or debit notes": 1}


@pytest.mark.parametrize("text", ["", "[]", "null", "hello", '{"data": {}}', '{"data": {"gstin": "x", "rtnprd": "132026", "docdata": {}}}',
                                  '{"data": {"gstin": "x", "rtnprd": "112026", "docdata": {"b2b": [{"ctin": "x"}]}}}'])
def test_other_files_are_refused(text):
    with pytest.raises(FileProblem, match="GSTR-2B"):
        read_gstr2b(text)


def test_reverse_charge_is_counted_not_compared():
    data = json.loads((SAMPLES / "gstr2b.json").read_text(encoding="utf-8"))
    data["data"]["docdata"]["b2b"][0]["inv"][0]["rev"] = "Y"
    statement = read_gstr2b(json.dumps(data))
    assert (len(statement.bills), statement.not_checked["reverse charge bills"]) == (6, 1)


@pytest.mark.parametrize("amount, text", [("0", "₹0"), ("999.5", "₹1,000"), ("18400", "₹18,400"), ("123456", "₹1,23,456"), ("12345678", "₹1,23,45,678")])
def test_rupees(amount, text):
    assert rupees(Decimal(amount)) == text
