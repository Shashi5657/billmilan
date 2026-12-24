import { sum } from "./format";
import type { AnswerValue, Result } from "./types";

/** The person's answer to "is this the same bill?", by position in the list of results. */
export type Answers = Record<number, AnswerValue>;

/** The answers that were saved earlier. */
export function savedAnswers(results: Result[]): Answers {
  return Object.fromEntries(results.flatMap((r, index) => (r.answer ? [[index, r.answer]] : [])));
}

/** Applies the answers. Two different bills become one missing bill and one without a paper bill. */
export function applyAnswers(results: Result[], answers: Answers): Result[] {
  return results.flatMap((result, index): Result[] => {
    if (result.status !== "Probably the same bill" || !answers[index]) return [result];
    if (answers[index] === "same") return [{ ...result, status: "Matched" }];
    return [
      { ...result, status: "Not reported", entry: null, at_risk: result.bill!.tax,
        reason: "You said that the similar bill in GSTR-2B is a different one." },
      { ...result, status: "No bill found", bill: null, reason: "Look for this bill." },
    ];
  });
}

export function totals(results: Result[]) {
  const billTax = (list: Result[]) => sum(list.map((r) => (r.bill ? r.bill.tax : "0")));
  return {
    atRisk: sum(results.map((r) => r.at_risk)),
    matched: billTax(results.filter((r) => r.status === "Matched")),
    toConfirm: billTax(results.filter((r) => r.status === "Probably the same bill")),
  };
}
