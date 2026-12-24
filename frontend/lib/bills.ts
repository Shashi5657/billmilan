import type { CheckedPhoto, Fields } from "./types";

/** One bill on the screen, from the chosen photo to the accepted bill. */
export type Item = {
  id: string;
  label: string;
  photo?: string; // address of the picture
  file?: File; // only until it has been read
  state: "waiting" | "reading" | "read" | "failed";
  error?: string;
  checked?: CheckedPhoto;
  kept?: boolean; // the person said: use it, although a check failed
};

export type Action =
  | { type: "add"; items: Item[] }
  | { type: "reading"; id: string }
  | { type: "read"; id: string; checked: CheckedPhoto }
  | { type: "failed"; id: string; error: string }
  | { type: "again"; id: string }
  | { type: "keep"; id: string }
  | { type: "remove"; id: string };

export function update(items: Item[], action: Action): Item[] {
  if (action.type === "add") return [...items, ...action.items];
  if (action.type === "remove") return items.filter((item) => item.id !== action.id);
  return items.map((item): Item => {
    if (item.id !== action.id) return item;
    switch (action.type) {
      case "reading": return { ...item, state: "reading" };
      // A changed bill must be accepted again, so an old "keep" does not count any more.
      case "read": return { ...item, state: "read", file: undefined, checked: action.checked, kept: false };
      case "failed": return { ...item, state: "failed", error: action.error };
      case "again": return { ...item, state: "waiting", error: undefined };
      case "keep": return { ...item, kept: item.checked?.usable ?? false };
    }
  });
}

export function isReady(item: Item): boolean {
  if (item.state !== "read" || !item.checked?.usable) return false;
  return item.kept || Object.keys(item.checked.problems).length === 0;
}

export function needsReview(item: Item): boolean {
  return item.state === "read" && !isReady(item);
}

export const EMPTY_FIELDS: Fields = {
  document: "tax_invoice", supplier_name: null, supplier_gstin: null, buyer_gstin: null, bill_number: null,
  bill_date: null, taxable_value: null, cgst: null, sgst: null, igst: null, cess: null, round_off: null, total: null,
};
