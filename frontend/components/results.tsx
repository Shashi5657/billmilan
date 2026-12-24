"use client";

import { useState } from "react";
import { count, day, month, rupees } from "@/lib/format";
import { supplierMessages, whatsappLink } from "@/lib/message";
import { applyAnswers, savedAnswers, totals } from "@/lib/result";
import type { AnswerValue, Bill, Report, Result, Shop, Status } from "@/lib/types";

// In the order in which the shop should work on them.
const GROUPS: { status: Status; title: string; help: string }[] = [
  { status: "Not reported", title: "Not reported by the supplier", help: "These bills are not in GSTR-2B." },
  { status: "Amounts differ", title: "Different amounts", help: "The same bill, but the two sides don’t agree." },
  { status: "Credit not allowed", title: "Credit not allowed", help: "GSTR-2B has this bill, but marks its credit as not available." },
  { status: "No bill found", title: "In GSTR-2B, but not in your bills", help: "Look for the paper bill. If you never bought this, tell your accountant." },
  { status: "Entered twice", title: "Entered twice", help: "Counted only once." },
  { status: "Not due yet", title: "From a later month", help: "Compare these with the next GSTR-2B." },
  { status: "Matched", title: "Matched", help: "Nothing to do." },
];

type Props = {
  report: Report;
  shop: Shop;
  onBack: () => void;
  onAnswer?: (result: Result, answer: AnswerValue) => Promise<void>;
};

export function Results({ report, shop, onBack, onAnswer }: Props) {
  const [answers, setAnswers] = useState(() => savedAnswers(report.results));
  const [error, setError] = useState("");
  const results = applyAnswers(report.results, answers);
  const total = totals(results);
  const messages = supplierMessages(results, shop, report.period_end);
  const questions = report.results.flatMap((result, index) => (result.status === "Probably the same bill" ? [{ result, index }] : []));
  const notChecked = Object.entries(report.not_checked);

  async function give(index: number, answer: AnswerValue) {
    const before = answers;
    setAnswers({ ...answers, [index]: answer }); // show it at once, and undo it if saving fails
    setError("");
    try {
      await onAnswer?.(report.results[index], answer);
    } catch (problem) {
      setAnswers(before);
      setError((problem as Error).message);
    }
  }

  return (
    <main>
      <section className="bg-pink-copy">
        <div className="gutter py-10 lg:py-14">
          <button className="link min-h-11 cursor-pointer" onClick={onBack}>Back to the bills</button>
          <h1 className="mt-4 text-2xl sm:text-3xl">Tax credit at risk in {month(report.period_end)}</h1>
          <p className="wide numbers mt-2 text-7xl text-stamp sm:text-8xl" aria-live="polite">{rupees(total.atRisk)}</p>
          <p className="mt-4 text-lg">
            {rupees(total.matched)} is matched.{" "}
            {total.toConfirm > 0 && <strong>{rupees(total.toConfirm)} waits for your answer below.</strong>}
          </p>
        </div>
      </section>

      {questions.length > 0 && (
        <section className="bg-yellow-copy">
          <div className="gutter py-10">
            <h2 className="text-3xl">Is this the same bill?</h2>
            {error && <p role="alert" className="mt-3 font-semibold text-stamp">{error}</p>}
            <ul className="mt-6 grid gap-6">
              {questions.map(({ result, index }) => (
                <li key={index} className="grid items-center gap-x-8 gap-y-4 lg:grid-cols-[minmax(0,1fr)_auto]">
                  <Pair result={result} />
                  <fieldset className="flex gap-3">
                    <legend className="sr-only">Is bill {result.bill!.number} the same as {result.entry!.number}?</legend>
                    {(["same", "different"] as const).map((answer) => (
                      <button key={answer} aria-pressed={answers[index] === answer}
                        className={answers[index] === answer ? "button" : "button-plain"}
                        onClick={() => give(index, answer)}>
                        {answer === "same" ? "Yes, same" : "No, different"}
                      </button>
                    ))}
                  </fieldset>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      <div className="gutter py-10 lg:py-14">
        {messages.length > 0 && (
          <section className="mb-14">
            <h2 className="text-3xl">Messages to your suppliers</h2>
            <p className="mt-2 max-w-[62ch]">WhatsApp opens with the text. You choose the contact, and nothing is sent until you press send.</p>
            <ul className="mt-5 border-t-2 border-carbon">
              {messages.map((message) => (
                <li key={message.gstin} className="grid gap-x-8 gap-y-3 border-b border-rule py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
                  <details>
                    <summary className="min-h-11 cursor-pointer content-center text-lg">
                      <strong>{message.supplier}</strong>, {count(message.bills, "bill")}
                    </summary>
                    <p className="mt-2 max-w-[60ch] rounded-md bg-pink-soft p-4 whitespace-pre-line">{message.text}</p>
                  </details>
                  <a className="button justify-self-start" href={whatsappLink(message.text)} target="_blank" rel="noreferrer">Open in WhatsApp</a>
                </li>
              ))}
            </ul>
          </section>
        )}

        {GROUPS.map(({ status, title, help }) => {
          const group = results.filter((result) => result.status === status);
          if (!group.length) return null;
          return (
            <section key={status} className="mb-12">
              <h2 className="text-2xl">{title} <span className="font-normal text-carbon-soft">({group.length})</span></h2>
              <p className="mt-1 text-carbon-soft">{help}</p>
              <ul className="mt-4 grid gap-5">
                {group.map((result, index) => (
                  <li key={index}><Pair result={result} /></li>
                ))}
              </ul>
            </section>
          );
        })}

        {notChecked.length > 0 && (
          <p className="border-t-2 border-carbon pt-5">
            <strong>Not compared:</strong> {notChecked.map(([name, number]) => `${number} ${name}`).join(", ")}. Your accountant must look at these.
          </p>
        )}
      </div>
    </main>
  );
}

/** The bill on white and the government's copy on pink, next to each other. */
function Pair({ result }: { result: Result }) {
  const { bill, entry, at_risk, reason, status } = result;
  return (
    <div>
      <div className="grid overflow-hidden rounded-md border border-carbon/25 sm:grid-cols-2">
        <Side title="Your bill" bill={bill} other={entry} className="bg-white" />
        <Side title="GSTR-2B" bill={entry} other={bill} className="border-t border-carbon/25 bg-pink-copy sm:border-t-0 sm:border-l" />
      </div>
      {(Number(at_risk) > 0 || (reason && status !== "Amounts differ" && status !== "No bill found")) && (
        <p className="mt-1.5">
          {Number(at_risk) > 0 && <strong className="text-stamp">{rupees(at_risk)} at risk. </strong>}
          {status !== "Amounts differ" && reason}
        </p>
      )}
    </div>
  );
}

function Side({ title, bill, other, className }: { title: string; bill: Bill | null; other: Bill | null; className: string }) {
  if (!bill) {
    return <div className={`content-center px-4 py-3 text-carbon-soft ${className}`}>{title}: <strong>nothing here</strong></div>;
  }
  const differs = (name: "number" | "date" | "taxable" | "tax" | "supplier_gstin") => {
    if (!other) return "";
    const same = name === "taxable" || name === "tax" ? Math.abs(Number(bill[name]) - Number(other[name])) <= 1 : bill[name] === other[name];
    return same ? "" : "font-semibold underline decoration-stamp decoration-2 underline-offset-4";
  };
  return (
    <div className={`px-4 py-3 ${className}`}>
      <p className="flex flex-wrap justify-between gap-x-4">
        <strong>{bill.supplier_name || bill.supplier_gstin}</strong>
        <span className="text-carbon-soft">{title}</span>
      </p>
      <p className="numbers flex flex-wrap gap-x-5">
        <span className={differs("number")}>{bill.number}</span>
        <span className={differs("date")}>{day(bill.date)}</span>
        {differs("supplier_gstin") && <span className={differs("supplier_gstin")}>{bill.supplier_gstin}</span>}
      </p>
      <p className="numbers flex flex-wrap gap-x-5">
        <span>Price <span className={differs("taxable")}>{rupees(bill.taxable)}</span></span>
        <span>GST <span className={differs("tax")}>{rupees(bill.tax)}</span></span>
      </p>
    </div>
  );
}
