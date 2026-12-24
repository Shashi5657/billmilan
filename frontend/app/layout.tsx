import type { Metadata } from "next";
import "@fontsource-variable/anek-latin/standard.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "BillMilan: compare your bills with GSTR-2B", template: "%s | BillMilan" },
  description:
    "Take photos of your purchase bills, compare them with GSTR-2B, and see which GST credit is at risk and why.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body className="antialiased">{children}</body>
    </html>
  );
}
