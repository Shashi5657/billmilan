"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { saveAnswer } from "@/lib/api";
import { lastMonths, month as monthName } from "@/lib/format";
import type { Me } from "@/lib/types";
import { useMe } from "@/lib/use-me";
import { useSavedBills } from "@/lib/use-saved-bills";
import { AccountHeader } from "./account-nav";
import { Checker } from "./checker";
import { Loading, SiteFooter } from "./site-header";

const PROVIDERS: Record<string, string> = { groq: "Groq", gemini: "Google" };

export function MyBills({ month }: { month: string }) {
  const { me, error } = useMe();
  return (
    <>
      <AccountHeader me={me} />
      {me ? <Month key={month} me={me} month={month} /> : <Loading error={error} />}
      <SiteFooter />
    </>
  );
}

function Month({ me, month }: { me: Me; month: string }) {
  const router = useRouter();
  const [error, setError] = useState("");
  const onError = useCallback((problem: Error) => setError(problem.message), []);
  const { source, isLoaded, isUploading } = useSavedBills(month, me.shop!.gstin, !me.reads_in_background, onError);

  // Saved photos are safe on the server, but one that is still on its way would be lost.
  useEffect(() => {
    if (!isUploading) return;
    const ask = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [isUploading]);

  if (!isLoaded) return <Loading error={error} />;
  const months = lastMonths(new Date(), 18);
  return (
    <Checker
      title="Your bills"
      intro={`Add the purchase bills of one month. Each photo is sent to ${PROVIDERS[me.ai_provider] ?? me.ai_provider}, an AI provider, to be read, so don’t add bills that you must not share.`}
      picker={
        <label className="flex items-center gap-3 font-semibold">
          Month
          <select className="field w-auto" value={month} onChange={(event) => router.push(`/bills/${event.target.value}`)}>
            {(months.includes(month) ? months : [month, ...months]).map((m) => <option key={m} value={m}>{monthName(m)}</option>)}
          </select>
        </label>
      }
      shop={me.shop!}
      bills={source}
      onAnswer={(result, answer) => saveAnswer(result.bill_id!, answer, result.entry_key!)}
    />
  );
}
