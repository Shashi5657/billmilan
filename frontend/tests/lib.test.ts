import { describe, expect, test } from "vitest";
import { EMPTY_FIELDS, isReady, needsReview, update, type Item } from "../lib/bills";
import { day, month, rupees, sum } from "../lib/format";
import { supplierMessages, whatsappLink } from "../lib/message";
import { applyAnswers, totals } from "../lib/result";
import type { Bill, Result } from "../lib/types";

const bill = (number: string, tax = "180", supplier = "A"): Bill => ({
  supplier_gstin: supplier, supplier_name: `Shop ${supplier}`, number, date: "2026-11-05",
  taxable: "1000", cgst: "90", sgst: "90", igst: "0", cess: "0", tax,
});
const result = (status: Result["status"], at_risk = "0", changes: Partial<Result> = {}): Result => ({
  status, reason: "", at_risk, bill: bill("1"), entry: null, ...changes,
});

test("money and dates are written the Indian way", () => {
  expect(rupees("1234567.40")).toBe("₹12,34,567");
  expect(sum(["0.1", "0.2"])).toBe(0.3);
  expect(day("2026-11-05")).toBe("05-11-2026");
  expect(month("2026-11-30")).toBe("November 2026");
});

describe("is this the same bill?", () => {
  const unsure = result("Probably the same bill", "0", { entry: bill("01") });

  test("no answer yet: nothing changes, and its tax waits", () => {
    expect(totals(applyAnswers([unsure], {}))).toEqual({ atRisk: 0, matched: 0, toConfirm: 180 });
  });
  test("same: counted as matched", () => {
    expect(totals(applyAnswers([unsure], { 0: "same" }))).toEqual({ atRisk: 0, matched: 180, toConfirm: 0 });
  });
  test("different: its tax is at risk, and the other bill is shown too", () => {
    const list = applyAnswers([unsure], { 0: "different" });
    expect(list.map((r) => r.status)).toEqual(["Not reported", "No bill found"]);
    expect(totals(list)).toEqual({ atRisk: 180, matched: 0, toConfirm: 0 });
  });
});

describe("messages to suppliers", () => {
  const list = [
    result("Not reported", "180"),
    result("Amounts differ", "80", { bill: bill("2"), entry: { ...bill("2", "100"), taxable: "555" } }),
    result("Not reported", "180", { bill: bill("3", "180", "B") }),
    result("Matched"), result("Not due yet"), result("Entered twice"), result("No bill found", "0", { bill: null, entry: bill("9") }),
  ];
  const messages = supplierMessages(list, { name: "My & Shop", gstin: "37X" }, "2026-11-30");

  test("one message per supplier, only with problems the supplier can solve", () => {
    expect(messages.map((m) => [m.supplier, m.bills])).toEqual([["Shop A", 2], ["Shop B", 1]]);
    expect(messages[0].text).toContain("Bill 1, 05-11-2026: price ₹1,000, GST ₹180. It is not in our GSTR-2B.");
    expect(messages[0].text).toContain("reported with price ₹555, GST ₹100");
    expect(messages[0].text).not.toContain("Bill 3");
  });
  test("special characters survive the link", () => {
    const link = new URL(whatsappLink(messages[0].text));
    expect(link.searchParams.get("text")).toBe(messages[0].text);
  });
});

describe("the list of bills", () => {
  const checked = (problems = {}, usable = true) => ({ fields: EMPTY_FIELDS, problems, usable });
  const item: Item = { id: "a", label: "a.jpg", state: "read", checked: checked({ total: "?" }) };

  test("a bill with a problem waits until the person keeps it", () => {
    expect(needsReview(item)).toBe(true);
    expect(isReady(update([item], { type: "keep", id: "a" })[0])).toBe(true);
  });
  test("a bill that misses an important value can't be kept", () => {
    const [kept] = update([{ ...item, checked: checked({ bill_date: "?" }, false) }], { type: "keep", id: "a" });
    expect(isReady(kept)).toBe(false);
  });
  test("after a change, it must be kept again", () => {
    const [kept] = update([item], { type: "keep", id: "a" });
    expect(isReady(update([kept], { type: "read", id: "a", checked: checked({ total: "still wrong" }) })[0])).toBe(false);
  });
});
