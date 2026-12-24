"use client";

import Link from "next/link";

export function SiteHeader({ children }: { children?: React.ReactNode }) {
  return (
    <header className="border-b border-carbon/15">
      <div className="gutter flex min-h-16 flex-wrap items-center justify-between gap-x-6 gap-y-1 py-2">
        <Link href="/" className="wide text-2xl">BillMilan</Link>
        <nav className="flex items-center gap-5">{children}</nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="bg-carbon py-8 text-white">
      <div className="gutter flex flex-wrap justify-between gap-x-10 gap-y-3">
        <p className="max-w-[62ch]">
          BillMilan compares two lists. It does not file returns or give tax advice. Ask your accountant before
          you claim or change anything.
        </p>
        <a className="link self-start decoration-white/60" href="https://github.com/Shashi5657/billmilan">Code on GitHub</a>
      </div>
    </footer>
  );
}

export function Loading({ text = "Loading…", error }: { text?: string; error?: string }) {
  return (
    <main className="gutter min-h-[60vh] py-16" role="status">
      <p className="text-xl">{error || text}</p>
      {error && <button className="button mt-5" onClick={() => location.reload()}>Try again</button>}
    </main>
  );
}
