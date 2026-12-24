import Link from "next/link";
import type { Me } from "@/lib/types";
import { SiteHeader } from "./site-header";

export function AccountHeader({ me }: { me?: Me }) {
  return (
    <SiteHeader>
      <Link className="link" href="/check">My bills</Link>
      {me?.is_admin && <Link className="link" href="/numbers">Numbers</Link>}
      <Link className="link" href="/account">Account</Link>
    </SiteHeader>
  );
}
