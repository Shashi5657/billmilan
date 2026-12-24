"use client";

import { useEffect, useState } from "react";
import { getNumbers } from "@/lib/api";
import { day } from "@/lib/format";
import type { Numbers } from "@/lib/types";
import { useMe } from "@/lib/use-me";
import { AccountHeader } from "./account-nav";
import { Loading, SiteFooter } from "./site-header";

export function NumbersPage() {
  const { me, error } = useMe();
  const [numbers, setNumbers] = useState<Numbers>();
  const [problem, setProblem] = useState("");
  useEffect(() => {
    if (me) getNumbers().then(setNumbers, (e: Error) => setProblem(e.message));
  }, [me]);

  return (
    <>
      <AccountHeader me={me} />
      {numbers ? <Page numbers={numbers} /> : <Loading error={error || problem} />}
      <SiteFooter />
    </>
  );
}

function Page({ numbers: n }: { numbers: Numbers }) {
  const requests = n.outcomes.reduce((total, row) => total + row.count, 0);
  const percent = (part: number, whole: number) => (whole ? `${Math.round((part / whole) * 100)}%` : "–");
  const busiest = Math.max(...n.by_day.map((d) => d.read + d.other), 1);
  const figures = [
    { value: n.read, label: "photos read" },
    { value: n.middle_seconds === null ? "–" : `${n.middle_seconds} s`, label: `normal time for one photo. The slowest 5% take ${n.slow_seconds ?? "–"} s or more` },
    { value: percent(n.needed_review, n.read), label: "of read photos needed a person" },
    { value: n.cost_per_photo === null ? "–" : `$${n.cost_per_photo}`, label: "would be the price of one photo without the free plan" },
  ];
  return (
    <main>
      <section className="bg-pink-copy">
        <div className="gutter py-10">
          <h1 className="text-4xl sm:text-5xl">AI in the last {n.days} days</h1>
          <dl className="mt-8 grid gap-x-8 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
            {figures.map((figure) => (
              <div key={figure.label} className="flex flex-col-reverse justify-end border-t-2 border-carbon pt-3">
                <dt>{figure.label}</dt>
                <dd className="wide numbers text-5xl">{figure.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
      <div className="gutter grid gap-14 py-12 lg:grid-cols-2">
        <section>
          <h2 className="text-2xl">Requests per day</h2>
          <p className="mt-1 text-carbon-soft">Dark: the photo was read. Red: any other answer.</p>
          {n.by_day.length === 0 && <p className="mt-4">Nothing yet.</p>}
          <ul className="numbers mt-4 grid gap-2">
            {n.by_day.map((d) => (
              <li key={d.day} className="grid grid-cols-[6.5rem_minmax(0,1fr)_6.5rem] items-center gap-3">
                <span>{day(d.day)}</span>
                <span className="flex h-5" aria-hidden>
                  <span className="bg-carbon" style={{ width: `${(d.read / busiest) * 100}%` }} />
                  <span className="bg-stamp" style={{ width: `${(d.other / busiest) * 100}%` }} />
                </span>
                <span>{d.read} and {d.other}</span>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="text-2xl">What the AI answered</h2>
          <table className="mt-4 w-full border-t-2 border-carbon text-left">
            <tbody>
              {n.outcomes.map((row) => (
                <tr key={row.outcome} className="border-b border-rule">
                  <th scope="row" className="py-2.5 font-normal first-letter:uppercase">{row.outcome}</th>
                  <td className="text-right font-semibold">{row.count}</td>
                  <td className="w-20 text-right text-carbon-soft">{percent(row.count, requests)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-6">Now: {n.waiting} waiting, {n.failed} failed. Today: {n.photos_today} of {n.photos_limit} photos used.</p>
          <p>{n.tokens.toLocaleString("en-IN")} tokens, about ${n.cost_dollars} without the free plan.</p>
          {n.unknown_price.length > 0 && <p>No price is known for {n.unknown_price.join(", ")}, so the cost is too low.</p>}
        </section>
      </div>
    </main>
  );
}
