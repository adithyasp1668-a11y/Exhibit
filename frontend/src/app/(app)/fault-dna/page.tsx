import { Suspense } from "react";
import { FaultDna } from "@/components/live/fault-dna";
type Selection = Promise<{ incident?: string | string[] }>;
async function Selected({ selection }: { selection: Selection }) {
  const { incident } = await selection;
  return <FaultDna id={typeof incident === "string" ? incident : undefined} />;
}
export default function Page({ searchParams }: { searchParams: Selection }) {
  return (
    <Suspense fallback={<p role="status">Loading possible causes…</p>}>
      <Selected selection={searchParams} />
    </Suspense>
  );
}
