"use client";

import { useState } from "react";

type FieldProps = { label: string; name: string; help?: string } & React.InputHTMLAttributes<HTMLInputElement>;

export function Field({ label, help, ...input }: FieldProps) {
  return (
    <label className="grid gap-1.5 font-semibold">
      {label}
      <input className="field" aria-describedby={help ? `${input.name}-help` : undefined} {...input} />
      {help && <span id={`${input.name}-help`} className="font-normal text-carbon-soft">{help}</span>}
    </label>
  );
}

type FormProps = { button: string; children: React.ReactNode; onSend: (values: Record<string, string>) => Promise<void> };

/** A form that shows its error, keeps what was typed, and can't be sent twice by a double click. */
export function Form({ button, children, onSend }: FormProps) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <form className="grid max-w-md gap-5" onSubmit={async (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
      setBusy(true);
      setError("");
      try {
        await onSend(values);
      } catch (problem) {
        setError((problem as Error).message);
      }
      setBusy(false);
    }}>
      {children}
      {error && <p role="alert" className="font-semibold text-stamp">{error}</p>}
      <button className="button justify-self-start" disabled={busy}>{busy ? "One moment…" : button}</button>
    </form>
  );
}

export function ShopFields({ gstin, name }: { gstin?: string; name?: string }) {
  return (
    <>
      <Field label="Your GST number" name="gstin" defaultValue={gstin} required maxLength={20} autoComplete="off" spellCheck={false}
        autoCapitalize="characters" className="field uppercase" help="Needed to check that each bill was made out to you." />
      <Field label="Shop name" name="name" defaultValue={name} maxLength={80} autoComplete="organization" help="Optional. Used in the messages to your suppliers." />
    </>
  );
}
