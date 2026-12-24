import type { CheckedPhoto, Fields, Report } from "./types";

/** One bill on the screen. */
export type Item = {
  id: string;
  label: string;
  photo?: string; // address of the picture
  state: "uploading" | "waiting" | "reading" | "read" | "failed";
  error?: string;
  checked?: CheckedPhoto;
  kept?: boolean; // the person said: use it, although a check failed
};

/** What the screens need. The sample shop does this in the browser, a real shop on the server. */
export type BillSource = {
  items: Item[];
  pauseSeconds: number; // the AI's free limit is reached for this long
  needsOpenPage?: boolean; // photos are only read while this page is open
  gstr2b?: string; // name of the file
  check: (id: string, fields: Fields) => Promise<void>;
  keep: (id: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
  report: () => Promise<Report>;
  readAgain?: (id: string) => Promise<void>;
  addPhotos?: (files: File[]) => void;
  addTyped?: () => Promise<string>;
  addGstr2b?: (file: File) => Promise<void>;
};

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

export function isBlank(fields: Fields): boolean {
  return Object.entries(fields).every(([name, value]) => name === "document" || name === "buyer_gstin" || !value);
}
