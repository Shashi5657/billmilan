import Link from "next/link";
import { SiteHeader } from "@/components/site-header";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="gutter py-20">
        <h1 className="text-4xl">This page does not exist</h1>
        <p className="mt-4"><Link className="link" href="/">Go to the first page</Link></p>
      </main>
    </>
  );
}
