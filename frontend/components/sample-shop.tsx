"use client";

import { useEffect, useState } from "react";
import { getSample } from "@/lib/api";
import type { Item } from "@/lib/bills";
import type { Sample } from "@/lib/types";
import { Checker } from "./checker";
import { SiteHeader } from "./site-header";

export function SampleShop() {
  const [sample, setSample] = useState<Sample>();
  const [error, setError] = useState("");

  useEffect(() => {
    getSample().then(setSample, (problem: Error) => setError(problem.message));
  }, []);

  if (!sample) {
    return (
      <>
        <SiteHeader />
        <main className="gutter py-16" role="status">
          <p className="text-xl">{error || "Opening the sample shop…"}</p>
          {error && <button className="button mt-5" onClick={() => location.reload()}>Try again</button>}
        </main>
      </>
    );
  }

  const items: Item[] = sample.photos.map(({ name, ...checked }) => ({
    id: name, label: name, state: "read", checked, photo: `/api/sample/photos/${name}`,
  }));
  return (
    <Checker
      sample
      shop={{ name: "Example Electricals", gstin: sample.shop_gstin }}
      firstItems={items}
      firstFile={{ name: "gstr2b.json", text: sample.gstr2b }}
    />
  );
}
