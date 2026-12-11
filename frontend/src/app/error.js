"use client"; // Error boundaries must be Client Components

import { useEffect } from "react";
import Link from "next/link";

export default function Error({ error, retry }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="skeuo-panel rounded-xl p-8 max-w-lg mx-auto text-center space-y-3" role="alert">
      <h1 className="text-lg font-semibold text-[#eceef2]">This view failed to load</h1>
      <p className="text-xs font-mono text-[#fca5a5] break-words">{error?.message || "Unknown error"}</p>
      <div className="flex justify-center gap-2">
        <button type="button" onClick={() => retry()} className="skeuo-btn skeuo-btn-primary px-4 py-2 rounded-md text-xs font-semibold">
          Try again
        </button>
        <Link href="/" className="skeuo-btn px-4 py-2 rounded-md text-xs">
          Go to the inbox
        </Link>
      </div>
    </div>
  );
}
