"""Two commands:

uv run billmilan read --shop 37EWJXT9430K1Z8 --save my-bills.csv samples/photos/*.jpg
uv run billmilan match my-bills.csv samples/gstr2b.json
"""

import argparse
import csv
import glob
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from .bills import COLUMNS, OPTIONAL, FileProblem, read_shop_bills
from .check import check
from .gstin import is_valid
from .gstr2b import read_gstr2b
from .match import Status, compare
from .vision import AIProblem, read_photo


def rupees(amount: Decimal) -> str:
    """123456 becomes ₹1,23,456, like toLocaleString("en-IN")."""
    text = str(int(amount.quantize(Decimal(1), "ROUND_HALF_UP")))
    head, last_three = text[:-3], text[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*groups, last_three])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows may not print ₹ otherwise
    parser = argparse.ArgumentParser(prog="billmilan")
    commands = parser.add_subparsers(dest="command", required=True)
    read = commands.add_parser("read", help="read bill photos with AI and save them as a list")
    read.add_argument("photos", nargs="+")
    read.add_argument("--shop", required=True, help="your shop's GST number")
    read.add_argument("--save", type=Path, required=True, help="the new CSV file")
    match = commands.add_parser("match", help="compare your list with GSTR-2B")
    match.add_argument("bills", type=Path)
    match.add_argument("gstr2b", type=Path)
    admin = commands.add_parser("admin", help="let an account see the numbers page")
    admin.add_argument("email")
    args = parser.parse_args()
    try:
        if args.command == "read":
            read_photos(args.photos, args.shop.strip().upper(), args.save)
        elif args.command == "admin":
            from .accounts import make_admin  # only this command needs the database
            print("Done." if make_admin(args.email) else "There is no account with this email.")
        else:
            match_bills(args.bills, args.gstr2b)
    except (FileProblem, AIProblem, OSError, UnicodeDecodeError) as problem:
        sys.exit(f"Error: {problem}")


def read_photos(names: list[str], shop_gstin: str, save: Path) -> None:
    if not is_valid(shop_gstin):
        raise FileProblem("Your shop's GST number has a mistake.")
    if save.exists():
        raise FileProblem(f"{save} already exists. Choose another name, so nothing is overwritten.")
    # Windows does not expand *.jpg by itself.
    paths = [Path(path) for name in names for path in (sorted(glob.glob(name)) or [name])]
    ready, doubtful = [], 0
    try:
        for path in paths:
            checked = check(read_photo(path.read_bytes()), shop_gstin, date.today())
            if checked.ready:
                ready.append(checked.bill)
                print(f"✓ {path.name}: {checked.bill.supplier_name}, {checked.bill.number}, tax {rupees(checked.bill.tax)}")
            else:
                doubtful += 1
                print(f"? {path.name}: " + " ".join(checked.problems.values()))
    finally:  # also after an error, so that bills already read (and paid for) are not lost
        if ready:
            with save.open("x", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow([*COLUMNS, OPTIONAL])
                for b in ready:
                    writer.writerow([b.supplier_gstin, b.supplier_name, b.number, f"{b.date:%d-%m-%Y}", b.taxable, b.cgst, b.sgst, b.igst, b.cess])
            print(f"\nSaved {len(ready)} bills in {save}.")
        if doubtful:
            print(f"{doubtful} need your eyes and are NOT in the file yet.")


def match_bills(bills_file: Path, gstr2b_file: Path) -> None:
    bills = read_shop_bills(bills_file.read_text(encoding="utf-8"))
    statement = read_gstr2b(gstr2b_file.read_text(encoding="utf-8"))
    results = compare(bills, statement.bills, statement.period_end)
    print(f"\n{len(bills)} bills compared with GSTR-2B for {statement.period_end:%B %Y}")
    print(f"Tax credit at risk: {rupees(sum(r.at_risk for r in results))}")
    to_confirm = sum(r.bill.tax for r in results if r.status is Status.PROBABLY_SAME)
    print(f"Please confirm:     {rupees(to_confirm)}")

    for status in Status:
        group = [r for r in results if r.status is status]
        if group:
            print(f"\n{status} ({len(group)})")
        for r in group:
            bill = r.bill or r.entry
            numbers = bill.number if not (r.bill and r.entry) or r.bill.number == r.entry.number else f"{r.bill.number} / {r.entry.number}"
            print(f"  {bill.supplier_name[:26]:27}{numbers:24}{bill.date:%d-%m-%Y}  tax {rupees(bill.tax):>8}  {r.reason}")
    if statement.not_checked:
        print("\nNot checked: " + ", ".join(f"{count} {name}" for name, count in statement.not_checked.items()))
    print("\nThis compares two lists. Ask your accountant before you claim or change anything.")
