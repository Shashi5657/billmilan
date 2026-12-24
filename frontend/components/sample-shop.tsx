"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getSample } from "@/lib/api";
import type { Sample } from "@/lib/types";
import { useSampleBills } from "@/lib/use-sample-bills";
import { Checker } from "./checker";
import { Loading, SiteFooter, SiteHeader } from "./site-header";

export function SampleShop() {
  const [sample, setSample] = useState<Sample>();
  const [error, setError] = useState("");
  useEffect(() => {
    getSample().then(setSample, (problem: Error) => setError(problem.message));
  }, []);

  return (
    <>
      <SiteHeader><Link className="link" href="/check">Check my bills</Link></SiteHeader>
      {sample ? <Ready sample={sample} /> : <Loading text="Opening the sample shop…" error={error} />}
      <SiteFooter />
    </>
  );
}

function Ready({ sample }: { sample: Sample }) {
  return (
    <Checker
      title="The sample shop’s bills"
      intro="Example Electricals has 14 photos for November 2026. AI has read them already. Finish the bills to review, then compare."
      shop={{ name: "Example Electricals", gstin: sample.shop_gstin }}
      bills={useSampleBills(sample)}
    />
  );
}
