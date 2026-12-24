import type { Item } from "./bills";
import type { CheckedPhoto, Fields, Me, Numbers, Report, Sample } from "./types";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function call<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("The server can't be reached. Check your internet connection.", 0);
  }
  if (response.status === 204) return undefined as T;
  const reply = await response.json().catch(() => null);
  if (response.ok) return reply;
  // The API's own messages are text. A list means that a field was missing or too long.
  throw new ApiError(typeof reply?.detail === "string" ? reply.detail : "Something is not filled in correctly.", response.status);
}

export const getMe = () => call<Me>("GET", "/me");
export const signIn = (email: string, password: string) => call("POST", "/sign-in", { email, password });
export const signUp = (email: string, password: string) => call("POST", "/sign-up", { email, password });
export const signOut = () => call("POST", "/sign-out");
export const saveShop = (gstin: string, name: string) => call("PUT", "/shop", { gstin, name });
export const deleteAccount = (password: string) => call("POST", "/delete-account", { password });
export const getNumbers = () => call<Numbers>("GET", "/numbers");

export type SavedBill = Pick<Item, "id" | "label" | "checked" | "kept"> & {
  state: "waiting" | "reading" | "read" | "failed";
  error: string | null;
  has_photo: boolean;
  wait_seconds: number;
};

export const getMonth = (month: string) => call<{ bills: SavedBill[]; gstr2b: string | null }>("GET", `/months/${month}`);
export const addTyped = (month: string, fields: Fields) => call<SavedBill>("POST", `/months/${month}/bills`, fields);
export const correctBill = (id: string, fields: Fields) => call<SavedBill>("PUT", `/bills/${id}`, fields);
export const keepBill = (id: string) => call<SavedBill>("POST", `/bills/${id}/keep`);
export const readAgain = (id: string) => call("POST", `/bills/${id}/read-again`);
export const removeBill = (id: string) => call("DELETE", `/bills/${id}`);
export const readNextPhoto = () => call<{ found: boolean }>("POST", "/work");
export const saveAnswer = (id: string, answer: string, entry_key: string) => call("POST", `/bills/${id}/answer`, { answer, entry_key });
export const saveGstr2b = (month: string, name: string, content: string) => call("PUT", `/months/${month}/gstr2b`, { name, content });
export const getReport = (month: string) => call<Report>("GET", `/months/${month}/report`);

export function addPhoto(month: string, name: string, photo: Blob): Promise<SavedBill> {
  const form = new FormData();
  form.append("photo", photo, name);
  return call("POST", `/months/${month}/photos`, form);
}

export const getSample = () => call<Sample>("GET", "/sample");
export const checkSampleBill = (fields: Fields) => call<CheckedPhoto>("POST", "/sample/check", { fields });
export const getSampleReport = (bills: Fields[]) => call<Report>("POST", "/sample/report", { bills });
