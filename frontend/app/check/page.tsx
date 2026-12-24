import type { Metadata } from "next";
import { Start } from "@/components/start";

export const metadata: Metadata = { title: "Check my bills" };

export default function Page() {
  return <Start />;
}
