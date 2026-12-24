// The shapes that the Python API sends. Money is text ("10476.07"), never a JavaScript number.

export const FIELD_NAMES = [
  "supplier_name", "supplier_gstin", "buyer_gstin", "bill_number", "bill_date",
  "taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total",
] as const;
export type FieldName = (typeof FIELD_NAMES)[number];

export type Fields = Record<FieldName, string | null> & { document: "tax_invoice" | "other" };

/** The key is a field name, or "document" or "tax" (all the tax fields together). */
export type Problems = Record<string, string>;

export type CheckedPhoto = { fields: Fields; problems: Problems; usable: boolean };

export type Bill = {
  supplier_gstin: string; supplier_name: string; number: string; date: string;
  taxable: string; cgst: string; sgst: string; igst: string; cess: string; tax: string;
};

export type Status =
  | "Matched" | "Probably the same bill" | "Amounts differ" | "Not reported"
  | "Credit not allowed" | "Not due yet" | "Entered twice" | "No bill found";

export type AnswerValue = "same" | "different";

export type Result = {
  status: Status; reason: string; at_risk: string; bill: Bill | null; entry: Bill | null;
  bill_id: string | null; entry_key: string | null; answer: AnswerValue | null;
};

export type Report = { period_end: string; not_checked: Record<string, number>; results: Result[] };

export type Sample = { shop_gstin: string; photos: (CheckedPhoto & { name: string })[] };

export type Shop = { gstin: string; name: string };

export type Me = { email: string; is_admin: boolean; shop: Shop | null; ai_provider: string; reads_in_background: boolean };

export type Numbers = {
  days: number; read: number; needed_review: number; waiting: number; failed: number;
  outcomes: { outcome: string; count: number }[];
  by_day: { day: string; read: number; other: number }[];
  middle_seconds: number | null; slow_seconds: number | null;
  tokens: number; cost_dollars: string; cost_per_photo: string | null; unknown_price: string[];
  photos_today: number; photos_limit: number;
};
