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

export type Result = { status: Status; reason: string; at_risk: string; bill: Bill | null; entry: Bill | null };

export type Report = { period_end: string; not_checked: Record<string, number>; results: Result[] };

export type Sample = {
  shop_gstin: string;
  photos: (CheckedPhoto & { name: string })[];
  gstr2b: string;
};
