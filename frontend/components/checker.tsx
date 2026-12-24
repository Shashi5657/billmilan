"use client";

import Link from "next/link";
import { useEffect, useReducer, useRef, useState } from "react";
import { Busy, getInfo, matchBills, readPhoto } from "@/lib/api";
import { EMPTY_FIELDS, isReady, needsReview, update, type Item } from "@/lib/bills";
import { count } from "@/lib/format";
import { shrink } from "@/lib/photo";
import type { Report } from "@/lib/types";
import { BillEditor } from "./bill-editor";
import { BillList } from "./bill-list";
import { Results } from "./results";
import { SiteFooter, SiteHeader } from "./site-header";

const PROVIDERS: Record<string, string> = { groq: "Groq", gemini: "Google" };

type Props = {
  sample?: boolean;
  shop: { name: string; gstin: string };
  firstItems?: Item[];
  firstFile?: { name: string; text: string };
};

export function Checker({ sample, shop, firstItems = [], firstFile }: Props) {
  const [items, dispatch] = useReducer(update, firstItems);
  const [selected, setSelected] = useState(() => firstItems.find(needsReview)?.id);
  const [gstr2b, setGstr2b] = useState(firstFile);
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [comparing, setComparing] = useState(false);
  const [waitUntil, setWaitUntil] = useState(0); // the AI's free limit: time of the next try
  const [provider, setProvider] = useState("an AI company");
  const nextId = useRef(1);
  const editor = useRef<HTMLDivElement>(null);
  const compareBar = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!sample) getInfo().then((info) => setProvider(PROVIDERS[info.ai_provider] ?? info.ai_provider), () => {});
  }, [sample]);

  // Reads one photo at a time. When one is finished, "items" changes and the next one starts.
  const next = items.some((item) => item.state === "reading") ? undefined : items.find((item) => item.state === "waiting");
  useEffect(() => {
    if (!next?.file) return;
    const { id, file } = next;
    const timer = setTimeout(async () => {
      dispatch({ type: "reading", id });
      try {
        dispatch({ type: "read", id, checked: await readPhoto(shop.gstin, await shrink(file)) });
      } catch (problem) {
        if (problem instanceof Busy) {
          setWaitUntil(Date.now() + problem.seconds * 1000);
          dispatch({ type: "again", id });
        } else {
          dispatch({ type: "failed", id, error: (problem as Error).message });
        }
      }
    }, Math.max(0, waitUntil - Date.now()));
    return () => clearTimeout(timer);
  }, [next, waitUntil, shop.gstin]);

  // Nothing is saved yet, so ask before the page is closed with bills on it.
  const hasOwnBills = !sample && items.length > 0;
  useEffect(() => {
    if (!hasOwnBills) return;
    const ask = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [hasOwnBills]);

  function open(id: string | undefined) {
    setSelected(id);
    requestAnimationFrame(() => {
      // On a phone the bill is below the list. When every bill is done, the next step is "Compare".
      const target = id ? editor.current : compareBar.current;
      const top = target?.getBoundingClientRect().top ?? 0;
      if (top < 0 || top > window.innerHeight * 0.6) target?.scrollIntoView({ block: id ? "start" : "nearest" });
    });
  }

  function addPhotos(files: FileList | null) {
    dispatch({
      type: "add",
      items: [...(files ?? [])].map((file) => ({
        id: `photo-${nextId.current++}`, label: file.name, file, photo: URL.createObjectURL(file), state: "waiting",
      })),
    });
  }

  function addTyped() {
    const id = `typed-${nextId.current++}`;
    const checked = {
      fields: { ...EMPTY_FIELDS, buyer_gstin: shop.gstin },
      problems: { document: "Fill in this bill, then press “Check this bill”." }, usable: false,
    };
    dispatch({ type: "add", items: [{ id, label: "Typed by hand", state: "read", checked }] });
    open(id);
  }

  function remove(id: string) {
    const photo = items.find((item) => item.id === id)?.photo;
    if (photo?.startsWith("blob:")) URL.revokeObjectURL(photo);
    dispatch({ type: "remove", id });
    openNext(id);
  }

  /** After one bill is done, show the next one that needs a person. */
  function openNext(doneId: string) {
    open(items.find((item) => item.id !== doneId && needsReview(item))?.id);
  }

  async function chooseFile(file: File | undefined) {
    if (file) setGstr2b({ name: file.name, text: await file.text() });
    setError("");
  }

  async function compare() {
    setComparing(true);
    setError("");
    try {
      const bills = items.filter(isReady).map((item) => item.checked!.fields);
      setReport(await matchBills(shop.gstin, bills, gstr2b!.text));
      window.scrollTo({ top: 0 });
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setComparing(false);
    }
  }

  const header = (
    <SiteHeader>
      {sample
        ? <Link className="link" href="/check">Check my bills</Link>
        : <span className="numbers">{shop.name || shop.gstin}</span>}
    </SiteHeader>
  );

  if (report) {
    return (
      <>
        {header}
        <Results report={report} shop={shop} onBack={() => { setReport(undefined); window.scrollTo({ top: 0 }); }} />
        <SiteFooter />
      </>
    );
  }

  const ready = items.filter(isReady).length;
  const review = items.filter(needsReview).length;
  const failed = items.filter((item) => item.state === "failed").length;
  const reading = items.length - ready - review - failed;
  const open_ = items.find((item) => item.id === selected && item.checked);

  // One reason at a time why the comparison can't start.
  const blocked =
    reading ? `${count(reading, "photo")} still to read.`
    : review ? `${count(review, "bill")} to review first. A bill left out here would look like a missing one.`
    : failed ? "Try the failed photos again, or remove them."
    : !ready ? "Add at least one bill."
    : !gstr2b ? "Add your GSTR-2B file."
    : "";

  return (
    <>
      {header}
      <main>
        <section className="bg-pink-copy">
          <div className="gutter py-8 lg:py-10">
            <h1 className="text-4xl sm:text-5xl">{sample ? "The sample shop’s bills" : "Your bills"}</h1>
            <p className="mt-3 max-w-[68ch] text-lg">
              {sample
                ? "Example Electricals has 14 photos for November 2026. AI has read them already. Finish the bills to review, then compare."
                : `Add the purchase bills of one month. Each photo is sent to ${provider}, an AI provider, to be read, so don’t add bills that you must not share.`}
            </p>
            {!sample && (
              <div className="mt-5 flex flex-wrap gap-3">
                <label className="button focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-carbon">
                  Add bill photos
                  <input type="file" className="sr-only" accept="image/*" multiple
                    onChange={(event) => { addPhotos(event.target.files); event.target.value = ""; }} />
                </label>
                <button className="button-plain" onClick={addTyped}>Type a bill by hand</button>
              </div>
            )}
          </div>
        </section>

        {items.length > 0 && (
          <section className="gutter grid items-start gap-x-12 gap-y-8 py-8 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] lg:py-10">
            <BillList items={items} selected={selected} waitUntil={waitUntil} onOpen={open}
              onAgain={(id) => dispatch({ type: "again", id })} onRemove={remove} />
            <div ref={editor} className="scroll-mt-4">
              {open_ ? (
                <BillEditor
                  key={open_.id}
                  item={open_}
                  shopGstin={shop.gstin}
                  onChecked={(checked) => {
                    dispatch({ type: "read", id: open_.id, checked });
                    if (!Object.keys(checked.problems).length) openNext(open_.id);
                  }}
                  onKeep={() => { dispatch({ type: "keep", id: open_.id }); openNext(open_.id); }}
                  onRemove={() => remove(open_.id)}
                />
              ) : (
                <p className="text-lg text-carbon-soft">
                  {review ? "Choose a bill to review." : "Nothing to review. Choose any bill to see its photo and values."}
                </p>
              )}
            </div>
          </section>
        )}

        <section ref={compareBar} className="bottom-0 border-t-2 border-carbon bg-yellow-copy sm:sticky">
          <div className="gutter flex flex-wrap items-center justify-between gap-x-8 gap-y-3 py-4">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <span><strong>GSTR-2B:</strong> {gstr2b ? gstr2b.name : "no file yet"}</span>
              {!sample && (
                <label className="link cursor-pointer focus-within:outline-3 focus-within:outline-carbon">
                  {gstr2b ? "Change" : "Add the JSON file"}
                  <input type="file" className="sr-only" accept=".json,application/json"
                    onChange={(event) => { chooseFile(event.target.files?.[0]); event.target.value = ""; }} />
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

        {!sample && !gstr2b && (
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
      <SiteFooter />
    </>
  );
}
