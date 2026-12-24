"use client";

import { useState } from "react";
import { isBlank, isReady, type Item } from "@/lib/bills";
import type { FieldName, Fields, Problems } from "@/lib/types";

const LABELS: Record<FieldName, string> = {
  supplier_name: "Supplier", supplier_gstin: "Supplier’s GST number", buyer_gstin: "Your GST number on the bill",
  bill_number: "Bill number", bill_date: "Bill date", taxable_value: "Price before tax", cgst: "CGST", sgst: "SGST",
  igst: "IGST", cess: "Cess", round_off: "Round off", total: "Total to pay",
};
const WIDE: FieldName[] = ["supplier_name", "supplier_gstin", "buyer_gstin"];
const MONEY: FieldName[] = ["taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"];

type Props = {
  item: Item;
  firstFields: Fields;
  onCheck: (fields: Fields) => Promise<void>;
  onKeep: () => Promise<void>;
  onRemove: () => Promise<void>;
  onNext?: () => void;
};

export function BillEditor({ item, firstFields, onCheck, onKeep, onRemove, onNext }: Props) {
  const blank = isBlank(firstFields);
  const problems: Problems = blank ? {} : item.checked?.problems ?? {};
  const [fields, setFields] = useState(firstFields);
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function check(next: Fields) {
    run(async () => {
      await onCheck(next);
      setFields(next);
      setChanged(false);
    });
  }

  const wrong = (name: FieldName) => name in problems || ("tax" in problems && ["cgst", "sgst", "igst"].includes(name));
  const notABill = fields.document === "other";
  const messages = Object.values(problems);

  return (
    <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      {item.photo && (
        // A normal img: the photo is on this computer or already small.
        // eslint-disable-next-line @next/next/no-img-element
        <a href={item.photo} target="_blank" className="link block"><img src={item.photo} alt={`Photo of the bill ${fields.bill_number ?? item.label}`} className="max-h-[80vh] w-full rounded-md bg-carbon/10 object-contain" /><span className="mt-2 block">Open the photo in full size</span></a>
      )}
      <form onSubmit={(event) => { event.preventDefault(); check(fields); }}>
        <h2 className="text-2xl">{isReady(item) ? "This bill is ready" : item.photo ? "Compare with the photo" : "Fill in this bill"}</h2>
        {messages.length > 0 && (
          <ul className="mt-3 space-y-1 rounded-md bg-yellow-copy px-4 py-3">
            {messages.map((message) => <li key={message}>{message}</li>)}
          </ul>
        )}

        {!notABill && (
          <div className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3">
            {(Object.keys(LABELS) as FieldName[]).map((name) => (
              <label key={name} className={`grid content-start gap-1 ${WIDE.includes(name) ? "col-span-2" : ""}`}>
                <span className="font-semibold">{LABELS[name]}</span>
                <input
                  className={`field numbers ${wrong(name) ? "border-2 border-stamp bg-pink-soft" : ""}`}
                  value={fields[name] ?? ""}
                  maxLength={120}
                  inputMode={MONEY.includes(name) ? "decimal" : undefined}
                  placeholder={name === "bill_date" ? "DD-MM-YYYY" : undefined}
                  aria-invalid={wrong(name)}
                  autoComplete="off"
                  spellCheck={false}
                  onChange={(event) => { setFields({ ...fields, [name]: event.target.value || null }); setChanged(true); }}
                />
              </label>
            ))}
          </div>
        )}

        {error && <p role="alert" className="mt-4 font-semibold text-stamp">{error}</p>}
        <div className="mt-6 flex flex-wrap gap-3">
          {notABill
            ? <button type="button" className="button-plain" disabled={busy} onClick={() => check({ ...fields, document: "tax_invoice" })}>It is a tax invoice</button>
            : <button className="button" disabled={busy || (!changed && isReady(item))}>{busy ? "Checking…" : "Check this bill"}</button>}
          {!isReady(item) && item.checked?.usable && !changed && (
            <button type="button" className="button-plain" disabled={busy} onClick={() => run(onKeep)}>The bill really says this</button>
          )}
          <button type="button" className="button-plain" disabled={busy} onClick={() => run(onRemove)}>Remove</button>
          {onNext && !changed && <button type="button" className="button" onClick={onNext}>Next bill to review</button>}
        </div>
      </form>
    </div>
  );
}
