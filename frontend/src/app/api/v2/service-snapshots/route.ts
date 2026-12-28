import { NextRequest, NextResponse } from "next/server";

const apiInternalUrl =
  process.env.API_INTERNAL_URL?.replace(/\/+$/, "") || "http://127.0.0.1:8000";

const FORWARDED_HEADERS = ["authorization", "cookie", "origin", "sec-fetch-site"] as const;

/** GET-only proxy so POST /api/v2/service-snapshots intake stays unreachable from the browser origin. */
export async function GET(request: NextRequest) {
  const headers = new Headers();
  for (const name of FORWARDED_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const upstream = await fetch(`${apiInternalUrl}/api/v2/service-snapshots`, {
      method: "GET",
      headers,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(15_000),
    });
    const body = await upstream.text();
    const contentType = upstream.headers.get("content-type") || "application/json";
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "Content-Type": contentType,
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Can't connect to Exhibit right now." },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
