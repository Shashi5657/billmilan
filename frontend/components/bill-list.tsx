"use client";

import { isReady, type Item } from "@/lib/bills";
import { rupees } from "@/lib/format";

type Props = {
  items: Item[];
  openId?: string;
  pauseSeconds: number;
  needsOpenPage?: boolean;
  onOpen: (id: string) => void;
  onAgain: (id: string) => void;
  onRemove: (id: string) => void;
};

export function BillList({ items, openId, pauseSeconds, needsOpenPage, onOpen, onAgain, onRemove }: Props) {
  const done = items.filter((item) => item.state === "read").length;
  const busy = items.some((item) => item.state !== "read" && item.state !== "failed");
  return (
    <div>
      {busy && (
        <div className="mb-5">
          <p role="status">Read {done} of {items.length} photos</p>
          <progress className="mt-1 h-3 w-full appearance-none overflow-hidden rounded-sm bg-carbon/15 [&::-moz-progress-bar]:bg-carbon [&::-webkit-progress-bar]:bg-carbon/15 [&::-webkit-progress-value]:bg-carbon" value={done} max={items.length} aria-label="Photos read" />
          {pauseSeconds > 3 && pauseSeconds < Infinity && (
            <p className="text-carbon-soft">The AI’s free limit is reached. Reading continues {inTime(pauseSeconds)}. </p>
          )}
          <p className="text-carbon-soft">
            {needsOpenPage ? "Keep this page open. If you close it, reading continues when you come back." : "You can close this page. Reading continues without it."}
          </p>
        </div>
      )}
      <ul className="border-t-2 border-carbon">
        {items.map((item) => (
          <li key={item.id} className="border-b border-rule">
            {item.state === "read" ? (
              <button
                onClick={() => onOpen(item.id)}
                aria-pressed={item.id === openId}
                className={`flex min-h-14 w-full cursor-pointer items-center justify-between gap-3 px-2 py-2 text-left hover:bg-pink-soft ${item.id === openId ? "bg-pink-copy hover:bg-pink-copy" : ""}`}
              >
                <Name item={item} />
                {isReady(item)
                  ? <span className="shrink-0 font-semibold text-tick">{item.kept ? "Kept" : "Ready"}</span>
                  : <span className="shrink-0 rounded-sm bg-yellow-copy px-2 font-semibold">Review</span>}
              </button>
            ) : (
              <div className="flex min-h-14 flex-wrap items-center justify-between gap-x-3 px-2 py-2">
                <span className="min-w-0 truncate">{item.label}</span>
                {item.state === "failed" ? (
                  <>
                    <span className="flex gap-4">
                      <button className="link min-h-11 cursor-pointer" onClick={() => onAgain(item.id)}>Try again</button>
                      {item.photo && <button className="link min-h-11 cursor-pointer" onClick={() => onOpen(item.id)}>Type it in</button>}
                      <button className="link min-h-11 cursor-pointer" onClick={() => onRemove(item.id)}>Remove</button>
                    </span>
                    <span role="alert" className="w-full text-stamp">{item.error}</span>
                  </>
                ) : (
                  <span className="text-carbon-soft">{{ uploading: "Uploading…", reading: "Reading…", waiting: "Waiting" }[item.state]}</span>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Name({ item }: { item: Item }) {
  const fields = item.checked!.fields;
  return (
    <span className="min-w-0">
      <span className="block truncate font-semibold">{fields.supplier_name || item.label}</span>
      <span className="block truncate text-carbon-soft">
        {[fields.bill_number, fields.total && Number(fields.total.replace(/[^\d.]/g, "")) ? rupees(fields.total.replace(/[^\d.]/g, "")) : ""].filter(Boolean).join(", ") || item.label}
      </span>
    </span>
  );
}

function inTime(seconds: number): string {
  if (seconds < 90) return `in ${seconds} seconds`;
  if (seconds < 5400) return `in ${Math.round(seconds / 60)} minutes`;
  return `in ${Math.round(seconds / 3600)} hours`;
}
