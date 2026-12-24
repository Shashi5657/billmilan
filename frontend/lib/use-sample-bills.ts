import { useState } from "react";
import { checkSampleBill, getSampleReport } from "./api";
import { isReady, type BillSource, type Item } from "./bills";
import type { Sample } from "./types";

/** The sample shop: everything stays in the browser, so each visitor can change it freely. */
export function useSampleBills(sample: Sample): BillSource {
  const [items, setItems] = useState<Item[]>(() =>
    sample.photos.map(({ name, ...checked }) => ({
      id: name, label: name, state: "read", checked, photo: `/api/sample/photos/${name}`,
    })));
  const change = (id: string, values: Partial<Item>) =>
    setItems((list) => list.map((item) => (item.id === id ? { ...item, ...values } : item)));

  return {
    items,
    pauseSeconds: 0,
    gstr2b: "gstr2b.json",
    check: async (id, fields) => change(id, { checked: await checkSampleBill(fields), kept: false }),
    keep: async (id) => change(id, { kept: true }),
    remove: async (id) => setItems((list) => list.filter((item) => item.id !== id)),
    report: () => getSampleReport(items.filter(isReady).map((item) => item.checked!.fields)),
  };
}
