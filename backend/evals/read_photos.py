"""How well does the AI read the sample photos?

uv run python evals/read_photos.py          reads photos that have no saved reply yet (uses the AI)
uv run python evals/read_photos.py --saved  scores the saved replies again (free)

The seconds include waiting for the free limit. Reading one photo takes about 2 seconds.
"""

import json
import os
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

from billmilan.check import check
from billmilan.vision import AIProblem, PrintedText, read_photo

HERE = Path(__file__).parent
FIELDS = ["supplier_gstin", "number", "date", "taxable", "cgst", "sgst", "igst"]

sys.stdout.reconfigure(encoding="utf-8")
truth = json.loads((HERE / "photos.json").read_text("utf-8"))
model = os.getenv("LLM_MODEL", "qwen/qwen3.8-27b")
saved_file = HERE / "replies" / f"{model.replace('/', '_')}.json"
saved = json.loads(saved_file.read_text("utf-8")) if saved_file.exists() else {}

right = {name: 0 for name in FIELDS}
bills = counted = 0
outcome = {"accepted and right": [], "ACCEPTED BUT WRONG": [], "review needed, as expected": [], "sent to review, but fine": []}
for name, expected in truth["photos"].items():
    if name not in saved:
        if "--saved" in sys.argv:
            print(f"- {name}: no saved reply")
            continue
        start = time.time()
        try:
            printed = read_photo((HERE.parent / "samples" / "photos" / name).read_bytes())
        except AIProblem as problem:
            print(f"Stopped at {name}: {problem}")
            break
        saved[name] = {"seconds": round(time.time() - start, 1), "printed": printed.model_dump()}
        saved_file.parent.mkdir(exist_ok=True)
        saved_file.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", "utf-8")
    checked = check(PrintedText(**saved[name]["printed"]), truth["shop"], date.fromisoformat(truth["today"]))
    counted += 1
    wrong = []
    if expected["document"] == "tax_invoice":
        bills += 1
        for field in FIELDS:
            value = getattr(checked.bill, field, None)
            wanted = expected[field] if field in ("supplier_gstin", "number") else date.fromisoformat(expected[field]) if field == "date" else Decimal(expected[field])
            if value == wanted:
                right[field] += 1
            else:
                wrong.append(f"{field}: read {value}, should be {wanted}")
    if checked.ready:
        group = "ACCEPTED BUT WRONG" if wrong or expected["needs_review"] else "accepted and right"
    else:
        group = "review needed, as expected" if wrong or expected["needs_review"] else "sent to review, but fine"
    outcome[group].append(name)
    print(f"{name:26}{saved[name]['seconds']:5}s  {group}  {'; '.join(wrong)}  {' '.join(checked.problems.values())}")

print(f"\n{model}, {counted} photos")
for field, count in right.items():
    print(f"  {field:16}{count} of {bills}")
for group, names in outcome.items():
    print(f"  {group}: {len(names)}")
