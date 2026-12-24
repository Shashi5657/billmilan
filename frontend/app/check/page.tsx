import type { Metadata } from "next";
import { OwnShop } from "@/components/own-shop";

export const metadata: Metadata = { title: "Check my bills" };

export default function Page() {
  return <OwnShop />;
}
