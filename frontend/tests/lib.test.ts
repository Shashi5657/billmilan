import { describe, expect, test } from "vitest";
import { EMPTY_FIELDS, isBlank, isReady, needsReview, type Item } from "../lib/bills";
import { day, lastMonths, month, rupees, sum } from "../lib/format";
import { supplierMessages, whatsappLink } from "../lib/message";
import { applyAnswers, savedAnswers, totals } from "../lib/result";
import type { Bill, Result } from "../lib/types";

const bill = (number: string, tax = "180", supplier = "A"): Bill => ({
  supplier_gstin: supplier, supplier_name: `Shop ${supplier}`, number, date: "2026-11-05",
  taxable: "1000", cgst: "90", sgst: "90", igst: "0", cess: "0", tax,
});
const result = (status: Result["status"], at_risk = "0", changes: Partial<Result> = {}): Result => ({
  status, reason: "", at_risk, bill: bill("1"), entry: null, bill_id: null, entry_key: null, answer: null, ...changes,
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

describe("is a bill finished?", () => {
  const item = (problems = {}, usable = true, kept = false): Item => ({
    id: "a", label: "a.jpg", state: "read", kept, checked: { fields: EMPTY_FIELDS, problems, usable },
  });

  test("a bill with a problem waits until the person keeps it", () => {
    expect(isReady(item())).toBe(true);
    expect(needsReview(item({ total: "?" }))).toBe(true);
    expect(isReady(item({ total: "?" }, true, true))).toBe(true);
  });
  test("a bill that misses an important value is never ready", () => {
    expect(isReady(item({ bill_date: "?" }, false, true))).toBe(false);
  });
  test("a bill that is not read yet is neither ready nor to review", () => {
    const waiting: Item = { id: "a", label: "a.jpg", state: "waiting" };
    expect([isReady(waiting), needsReview(waiting)]).toEqual([false, false]);
  });
  test("a new typed bill is blank until something is filled in", () => {
    expect(isBlank({ ...EMPTY_FIELDS, buyer_gstin: "37X" })).toBe(true);
    expect(isBlank({ ...EMPTY_FIELDS, total: "5" })).toBe(false);
  });
});

test("saved answers go back to the right question", () => {
  const list = [result("Matched"), result("Probably the same bill", "0", { answer: "different" })];
  expect(savedAnswers(list)).toEqual({ 1: "different" });
});

test("the last months, also over the new year", () => {
  expect(lastMonths(new Date(2027, 0, 31), 3)).toEqual(["2026-12", "2026-11", "2026-10"]);
});
