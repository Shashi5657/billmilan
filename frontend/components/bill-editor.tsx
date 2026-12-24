"use client";

import { useState } from "react";
import { checkBill } from "@/lib/api";
import { isReady, type Item } from "@/lib/bills";
import type { CheckedPhoto, FieldName, Fields } from "@/lib/types";

const LABELS: Record<FieldName, string> = {
  supplier_name: "Supplier", supplier_gstin: "Supplier’s GST number", buyer_gstin: "Your GST number on the bill",
  bill_number: "Bill number", bill_date: "Bill date", taxable_value: "Price before tax", cgst: "CGST", sgst: "SGST",
  igst: "IGST", cess: "Cess", round_off: "Round off", total: "Total to pay",
};
const WIDE: FieldName[] = ["supplier_name", "supplier_gstin", "buyer_gstin"];
const MONEY: FieldName[] = ["taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"];

type Props = {
  item: Item;
  shopGstin: string;
  onChecked: (checked: CheckedPhoto) => void;
  onKeep: () => void;
  onRemove: () => void;
};

export function BillEditor({ item, shopGstin, onChecked, onKeep, onRemove }: Props) {
  const { problems, usable } = item.checked!;
  const [fields, setFields] = useState<Fields>(item.checked!.fields);
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function check(next: Fields) {
    setBusy(true);
    setError("");
    try {
      const checked = await checkBill(shopGstin, next);
      setFields(checked.fields);
      setChanged(false);
      onChecked(checked);
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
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
        <h2 className="text-2xl">{isReady(item) ? "This bill is ready" : "Compare with the photo"}</h2>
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
          {!isReady(item) && usable && !changed && (
            <button type="button" className="button-plain" onClick={onKeep}>The bill really says this</button>
          )}
          <button type="button" className="button-plain" onClick={onRemove}>Remove</button>
        </div>
      </form>
    </div>
  );
}
