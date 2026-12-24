"use client";

import Link from "next/link";
import { useState } from "react";
import { checkShop } from "@/lib/api";
import { Checker } from "./checker";
import { SiteFooter, SiteHeader } from "./site-header";

export function OwnShop() {
  const [shop, setShop] = useState<{ name: string; gstin: string }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (shop) return <Checker shop={shop} />;

  async function start(form: FormData) {
    const gstin = String(form.get("gstin")).replace(/\s/g, "").toUpperCase();
    setBusy(true);
    setError("");
    try {
      await checkShop(gstin);
      setShop({ name: String(form.get("name")).trim(), gstin });
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader><Link className="link" href="/sample">Try the sample shop</Link></SiteHeader>
      <main className="flex-1 bg-pink-copy">
        <div className="gutter py-12 lg:py-20">
          <h1 className="text-4xl sm:text-5xl">Start with your shop</h1>
          <p className="mt-4 max-w-[56ch] text-lg">Your GST number is needed to check that each bill was made out to you.</p>
          <form
            className="mt-8 grid max-w-md gap-5"
            onSubmit={(event) => {
              event.preventDefault(); // keeps what was typed if there is a mistake
              start(new FormData(event.currentTarget));
            }}
          >
            <label className="grid gap-1.5 font-semibold">
              Your GST number
              <input className="field uppercase" name="gstin" required maxLength={20} autoComplete="off" autoCapitalize="characters"
                spellCheck={false} aria-invalid={!!error} aria-describedby={error ? "gstin-error" : undefined} />
              {error && <span id="gstin-error" role="alert" className="text-stamp">{error}</span>}
            </label>
            <label className="grid gap-1.5 font-semibold">
              Shop name
              <input className="field" name="name" maxLength={80} autoComplete="organization" aria-describedby="name-help" />
              <span id="name-help" className="font-normal text-carbon-soft">Optional. Used in the messages to your suppliers.</span>
            </label>
            <button className="button justify-self-start" disabled={busy}>{busy ? "Checking…" : "Continue"}</button>
          </form>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
