import { NextResponse, type NextRequest } from "next/server";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8010";

/**
 * The browser only talks to this site, and /api/* is passed on to the Python API. The secret proves
 * to the API that the request comes from here, so it can believe the visitor's address.
 */
export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers);
  // Always set or removed here, so a visitor can't send them.
  headers.set("x-web-secret", process.env.WEB_SECRET ?? "");
  // Vercel writes this header itself. Elsewhere a visitor could fake it.
  const address = process.env.VERCEL ? request.headers.get("x-forwarded-for")?.split(",")[0].trim() : "";
  headers.set("x-visitor-address", address ?? "");

  const path = request.nextUrl.pathname.replace(/^\/api/, "");
  return NextResponse.rewrite(new URL(path + request.nextUrl.search, API_URL), { request: { headers } });
}

export const config = { matcher: "/api/:path*" };
