import type { CheckedPhoto, Fields, Report, Sample } from "./types";

/** The free limit is reached for a moment: try again after this many seconds. */
export class Busy extends Error {
  constructor(readonly seconds: number) {
    super("Busy");
  }
}

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("The server can't be reached. Check your internet connection.");
  }
  if (response.ok) return response.json();
  if (response.status === 429) throw new Busy(Number(response.headers.get("Retry-After")) || 20);
  const body = await response.json().catch(() => null);
  throw new Error(typeof body?.detail === "string" ? body.detail : "Something went wrong. Please try again.");
}

function post<T>(path: string, body: unknown): Promise<T> {
  return call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

export const getInfo = () => call<{ ai_provider: string }>("/info");
export const getSample = () => call<Sample>("/sample");
export const checkShop = (shop_gstin: string) => post<{ shop_gstin: string }>("/shop", { shop_gstin });
export const checkBill = (shop_gstin: string, fields: Fields) => post<CheckedPhoto>("/check", { shop_gstin, fields });
export const matchBills = (shop_gstin: string, bills: Fields[], gstr2b: string) =>
  post<Report>("/match", { shop_gstin, bills, gstr2b });

export function readPhoto(shop_gstin: string, photo: Blob): Promise<CheckedPhoto> {
  const form = new FormData();
  form.append("shop_gstin", shop_gstin);
  form.append("photo", photo, "bill.jpg");
  return call("/photos", { method: "POST", body: form });
}
