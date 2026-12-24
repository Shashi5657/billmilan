"""The whole path with the AI's real, saved replies: photo text, checks, then matching. Free to run."""

import json
from datetime import date
from pathlib import Path

from billmilan.check import check
from billmilan.gstr2b import read_gstr2b
from billmilan.match import Status, compare
from billmilan.vision import PrintedText

BACKEND = Path(__file__).parent.parent
TRUTH = json.loads((BACKEND / "evals/photos.json").read_text("utf-8"))
REPLIES = json.loads((BACKEND / "evals/replies/qwen_qwen3.8-27b.json").read_text("utf-8"))
CHECKED = {
    name: check(PrintedText(**reply["printed"]), TRUTH["shop"], date.fromisoformat(TRUTH["today"]))
    for name, reply in REPLIES.items()
}


def test_no_wrong_bill_is_accepted():
    assert len(CHECKED) == 14
    for name, checked in CHECKED.items():
        expected = TRUTH["photos"][name]
        if checked.ready:
            bill = checked.bill
            assert not expected["needs_review"], name
            assert (bill.supplier_gstin, bill.number, bill.date.isoformat()) == (expected["supplier_gstin"], expected["number"], expected["date"])
            assert [f"{x:.2f}" for x in (bill.taxable, bill.cgst, bill.sgst, bill.igst)] == [f"{float(expected[k]):.2f}" for k in ("taxable", "cgst", "sgst", "igst")]


def test_accepted_photos_are_matched_with_gstr2b():
    statement = read_gstr2b((BACKEND / "samples/gstr2b.json").read_text("utf-8"))
    results = compare([c.bill for c in CHECKED.values() if c.ready], statement.bills, statement.period_end)
    found = {r.bill.number: (r.status, int(r.at_risk)) for r in results if r.bill}
    assert found["EP/26-27/0412"] == found["DH1187"] == (Status.MATCHED, 0)
    assert found["INV-0012"] == found["2391"] == (Status.PROBABLY_SAME, 0)
    assert found["EP/26-27/0455"] == (Status.AMOUNTS_DIFFER, 3240)
    assert found["INV-0019"] == (Status.NOT_REPORTED, 7650)
