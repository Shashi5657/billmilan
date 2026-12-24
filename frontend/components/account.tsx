"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { deleteAccount, saveShop, signOut } from "@/lib/api";
import { useMe } from "@/lib/use-me";
import { AccountHeader } from "./account-nav";
import { Field, Form, ShopFields } from "./form";
import { Loading, SiteFooter } from "./site-header";

export function Account() {
  const router = useRouter();
  const { me, error } = useMe();
  const [saved, setSaved] = useState(false);

  return (
    <>
      <AccountHeader me={me} />
      {!me ? <Loading error={error} /> : (
        <main>
          <section className="bg-pink-copy">
            <div className="gutter flex flex-wrap items-end justify-between gap-6 py-10">
              <div>
                <h1 className="text-4xl sm:text-5xl">Account</h1>
                <p className="mt-3 text-lg wrap-anywhere">{me.email}</p>
              </div>
              <button className="button-plain" onClick={async () => { await signOut(); router.replace("/"); }}>Sign out</button>
            </div>
          </section>
          <div className="gutter grid gap-14 py-12 md:grid-cols-2">
            <section>
              <h2 className="mb-6 text-2xl">Your shop</h2>
              <Form button="Save" onSend={async ({ gstin, name }) => { setSaved(false); await saveShop(gstin, name); setSaved(true); }}>
                <ShopFields gstin={me.shop!.gstin} name={me.shop!.name} />
              </Form>
              <p role="status" className="mt-3 font-semibold text-tick">{saved && "Saved."}</p>
            </section>
            <section>
              <h2 className="text-2xl">Delete the account</h2>
              <p className="mt-3 mb-6 max-w-[48ch]">Deletes your shop, all bills, photos and GSTR-2B files at once. This can’t be undone.</p>
              <Form button="Delete everything" onSend={async ({ password }) => { await deleteAccount(password); router.replace("/"); }}>
                <Field label="Your password" name="password" type="password" required autoComplete="current-password" />
              </Form>
            </section>
          </div>
        </main>
      )}
      <SiteFooter />
    </>
  );
}
