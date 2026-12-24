import { day, month, rupees } from "./format";
import type { Result } from "./types";

export type SupplierMessage = { supplier: string; gstin: string; bills: number; text: string };

/** One message per supplier, about the bills that only the supplier can put right. */
export function supplierMessages(results: Result[], shop: { name: string; gstin: string }, periodEnd: string): SupplierMessage[] {
  const bySupplier = new Map<string, Result[]>();
  for (const result of results) {
    if (!result.bill || !["Not reported", "Amounts differ"].includes(result.status)) continue;
    const list = bySupplier.get(result.bill.supplier_gstin) ?? [];
    bySupplier.set(result.bill.supplier_gstin, [...list, result]);
  }

  return [...bySupplier].map(([gstin, list]) => {
    const lines = list.map(({ bill, entry }) => {
      const start = `• Bill ${bill!.number}, ${day(bill!.date)}: price ${rupees(bill!.taxable)}, GST ${rupees(bill!.tax)}.`;
      return entry
        ? `${start} It was reported with price ${rupees(entry.taxable)}, GST ${rupees(entry.tax)}.`
        : `${start} It is not in our GSTR-2B.`;
    });
    const from = shop.name.trim() ? `${shop.name.trim()} (GST number ${shop.gstin})` : `the shop with GST number ${shop.gstin}`;
    return {
      supplier: list[0].bill!.supplier_name || gstin,
      gstin,
      bills: list.length,
      text: [
        `Hello, this is ${from}.`,
        `We compared our bills with GSTR-2B for ${month(periodEnd)}:`,
        lines.join("\n"),
        "Please check this, and report or correct it in your GST return. Thank you.",
      ].join("\n\n"),
    };
  });
}

/** Opens WhatsApp with the text filled in. The person chooses the contact and presses send. */
export function whatsappLink(text: string): string {
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}
