import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { MyBills } from "@/components/my-bills";

export const metadata: Metadata = { title: "My bills" };

export default async function Page({ params }: { params: Promise<{ month: string }> }) {
  const { month } = await params;
  if (!/^20\d\d-(0[1-9]|1[0-2])$/.test(month)) notFound();
  return <MyBills month={month} />;
}
