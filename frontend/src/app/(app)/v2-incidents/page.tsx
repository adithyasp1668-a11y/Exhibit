import { notFound } from "next/navigation";
import { Suspense } from "react";
import { V2Incidents } from "@/components/workspace/v2-incidents";

export default function Page() {
  if (process.env.NEXT_PUBLIC_EXHIBIT_V2 !== "1") notFound();
  return (
    <Suspense
      fallback={
        <p className="quiet-note" role="status">
          Loading workflow incidents…
        </p>
      }
    >
      <V2Incidents />
    </Suspense>
  );
}
