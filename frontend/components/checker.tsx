"use client";

import { useRef, useState } from "react";
import { EMPTY_FIELDS, isReady, needsReview, type BillSource } from "@/lib/bills";
import { count } from "@/lib/format";
import type { AnswerValue, Report, Result, Shop } from "@/lib/types";
import { BillEditor } from "./bill-editor";
import { BillList } from "./bill-list";
import { Results } from "./results";

type Props = {
  title: string;
  intro: React.ReactNode;
  picker?: React.ReactNode;
  shop: Shop;
  bills: BillSource;
  onAnswer?: (result: Result, answer: AnswerValue) => Promise<void>;
};

/** Bills, review and result. It doesn't know if the bills are saved or only a sample. */
export function Checker({ title, intro, picker, shop, bills, onAnswer }: Props) {
  const { items } = bills;
  const [chosen, setChosen] = useState<string>();
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [comparing, setComparing] = useState(false);
  const editor = useRef<HTMLDivElement>(null);
  const compareBar = useRef<HTMLElement>(null);

  // Until the person chooses a bill, show the first one that needs a person.
  const open = items.find((item) => item.id === chosen) ?? items.find(needsReview);

  function scrollTo(target: React.RefObject<HTMLElement | null>, block: "start" | "nearest") {
    // On a phone the bill is below the list, so go there. On a wide screen it is already visible.
    requestAnimationFrame(() => {
      const top = target.current?.getBoundingClientRect().top ?? 0;
      if (top < 0 || top > window.innerHeight * 0.6) target.current?.scrollIntoView({ block });
    });
  }

  function choose(id: string) {
    setChosen(id);
    scrollTo(editor, "start");
  }

  /** After one bill is done, go to the next one, or to "Compare" when there is none. */
  function next(doneId: string) {
    setChosen(undefined);
    const more = items.some((item) => item.id !== doneId && needsReview(item));
    scrollTo(more ? editor : compareBar, more ? "start" : "nearest");
  }

  /** Runs an action and shows its error message, if there is one. */
  async function run(action: () => Promise<unknown> | undefined) {
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  async function compare() {
    setComparing(true);
    await run(async () => {
      setReport(await bills.report());
      window.scrollTo({ top: 0 });
    });
    setComparing(false);
  }

  if (report) {
    return <Results report={report} shop={shop} onAnswer={onAnswer} onBack={() => { setReport(undefined); window.scrollTo({ top: 0 }); }} />;
  }

  const ready = items.filter(isReady).length;
  const review = items.filter(needsReview).length;
  const failed = items.filter((item) => item.state === "failed").length;
  const reading = items.length - ready - review - failed;

  // One reason at a time why the comparison can't start.
  const blocked =
    reading ? `${count(reading, "photo")} still to read.`
    : review ? `${count(review, "bill")} to review first. A bill left out here would look like a missing one.`
    : failed ? "Some photos failed. Try them again, type them in, or remove them."
    : !ready ? "Add at least one bill."
    : !bills.gstr2b ? "Add your GSTR-2B file."
    : "";

  return (
    <main>
      <section className="bg-pink-copy">
        <div className="gutter py-8 lg:py-10">
          <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
            <h1 className="text-4xl sm:text-5xl">{title}</h1>
            {picker}
          </div>
          <p className="mt-3 max-w-[68ch] text-lg">{intro}</p>
          {bills.addPhotos && (
            <div className="mt-5 flex flex-wrap gap-3">
              <label className="button focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-carbon">
                Add bill photos
                <input type="file" className="sr-only" accept="image/*" multiple
                  onChange={(event) => { bills.addPhotos!([...(event.target.files ?? [])]); event.target.value = ""; }} />
              </label>
              <button className="button-plain" onClick={() => run(async () => choose(await bills.addTyped!()))}>Type a bill by hand</button>
            </div>
          )}
        </div>
      </section>

      {items.length > 0 && (
        <section className="gutter grid items-start gap-x-12 gap-y-8 py-8 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] lg:py-10">
          <BillList items={items} openId={open?.id} pauseSeconds={bills.pauseSeconds} needsOpenPage={bills.needsOpenPage} onOpen={choose}
            onAgain={(id) => run(() => bills.readAgain!(id))} onRemove={(id) => run(() => bills.remove(id))} />
          <div ref={editor} className="scroll-mt-4">
            {open && (open.checked || open.state === "failed") ? (
              <BillEditor
                key={open.id}
                item={open}
                firstFields={open.checked?.fields ?? { ...EMPTY_FIELDS, buyer_gstin: shop.gstin }}
                onCheck={(fields) => bills.check(open.id, fields)}
                onKeep={async () => { await bills.keep(open.id); next(open.id); }}
                onRemove={async () => { await bills.remove(open.id); next(open.id); }}
                onNext={review > 0 && isReady(open) ? () => next(open.id) : undefined}
              />
            ) : (
              <p className="text-lg text-carbon-soft">Nothing to review. Choose any bill to see its photo and values.</p>
            )}
          </div>
        </section>
      )}

      <section ref={compareBar} className="bottom-0 border-t-2 border-carbon bg-yellow-copy sm:sticky">
        <div className="gutter flex flex-wrap items-center justify-between gap-x-8 gap-y-3 py-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="wrap-anywhere"><strong>GSTR-2B:</strong> {bills.gstr2b ?? "no file yet"}</span>
            {bills.addGstr2b && (
              <label className="link cursor-pointer focus-within:outline-3 focus-within:outline-carbon">
                {bills.gstr2b ? "Change" : "Add the JSON file"}
                <input type="file" className="sr-only" accept=".json,application/json"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) run(() => bills.addGstr2b!(file));
                    event.target.value = "";
                  }} />
              </label>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <p role="status" className={error ? "font-semibold text-stamp" : ""}>{error || blocked || `${count(ready, "bill")} ready.`}</p>
            <button className="button" disabled={!!blocked || comparing} onClick={compare}>
              {comparing ? "Comparing…" : "Compare with GSTR-2B"}
            </button>
          </div>
        </div>
      </section>

      {bills.addGstr2b && !bills.gstr2b && (
        <section className="gutter py-10">
          <h2 className="text-2xl">Where to find the GSTR-2B file</h2>
          <ol className="mt-4 max-w-[62ch] list-decimal space-y-2 pl-6">
            <li>Sign in on the GST portal, gst.gov.in, and open the returns dashboard.</li>
            <li>Choose the financial year and the month, then open GSTR-2B.</li>
            <li>Choose download, then the JSON file. If you get a ZIP, open it and use the file inside.</li>
          </ol>
        </section>
      )}
    </main>
  );
}
