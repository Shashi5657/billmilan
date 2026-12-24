import type { Metadata } from "next";
import { SampleShop } from "@/components/sample-shop";

export const metadata: Metadata = { title: "Sample shop" };

export default function Page() {
  return <SampleShop />;
}
