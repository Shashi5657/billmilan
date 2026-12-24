"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { type ApiError, getMe, saveShop, signIn, signUp } from "@/lib/api";
import { lastMonths } from "@/lib/format";
import { Field, Form, ShopFields } from "./form";
import { Loading, SiteFooter, SiteHeader } from "./site-header";

/** The way in: sign in or create an account, then add the shop, then go to the bills. */
export function Start() {
  const router = useRouter();
  const [step, setStep] = useState<"loading" | "sign-in" | "sign-up" | "shop">("loading");
  const [error, setError] = useState("");

  const goOn = useCallback(() => getMe().then(
    (me) => (me.shop ? router.replace(`/bills/${lastMonths(new Date(), 1)[0]}`) : setStep("shop")),
    (problem: ApiError) => (problem.status === 401 ? setStep("sign-in") : setError(problem.message)),
  ), [router]);
  useEffect(() => {
    goOn();
  }, [goOn]);

  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader><Link className="link" href="/sample">Try the sample shop</Link></SiteHeader>
      {step === "loading" ? <Loading error={error} /> : (
        <main className="flex-1 bg-pink-copy">
          <div className="gutter py-12 lg:py-20">
            {step === "shop" ? (
              <>
                <h1 className="mb-8 text-4xl sm:text-5xl">Add your shop</h1>
                <Form key="shop" button="Continue" onSend={async ({ gstin, name }) => { await saveShop(gstin, name); await goOn(); }}>
                  <ShopFields />
                </Form>
              </>
            ) : (
              <>
                <h1 className="mb-8 text-4xl sm:text-5xl">{step === "sign-in" ? "Sign in" : "Create an account"}</h1>
                <Form
                  key={step}
                  button={step === "sign-in" ? "Sign in" : "Create account"}
                  onSend={async ({ email, password }) => { await (step === "sign-in" ? signIn : signUp)(email, password); await goOn(); }}
                >
                  <Field label="Email" name="email" type="email" required maxLength={200} autoComplete="email" />
                  {step === "sign-in"
                    ? <Field label="Password" name="password" type="password" required maxLength={200} autoComplete="current-password" />
                    : <Field label="Password" name="password" type="password" required minLength={10} maxLength={200} autoComplete="new-password"
                        help="At least 10 characters. Keep it safe: it can’t be reset by email yet." />}
                </Form>
                <p className="mt-6">
                  {step === "sign-in" ? "New here? " : "Already have an account? "}
                  <button className="link min-h-11 cursor-pointer" onClick={() => setStep(step === "sign-in" ? "sign-up" : "sign-in")}>
                    {step === "sign-in" ? "Create an account" : "Sign in"}
                  </button>
                </p>
              </>
            )}
          </div>
        </main>
      )}
      <SiteFooter />
    </div>
  );
}
