import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft, Fingerprint } from "lucide-react";
import {
  Blank,
  Heading,
  OfflineBadge,
  Panel,
} from "@/components/workspace/common";
type Selection = Promise<{ incident?: string | string[] }>;
async function Dna({ selection }: { selection: Selection }) {
  const { incident } = await selection;
  const id = typeof incident === "string" ? incident : undefined;
  return (
    <>
      <Heading
        title="Fault DNA"
        description={
          id
            ? `Evidence relationships for case · ${id}`
            : "Compare candidate causes against supporting and contradicting observations."
        }
      />
      <section className="dna-banner">
        <Fingerprint aria-hidden="true" strokeWidth={0.8} />
        <div>
          <h2>Fault signature</h2>
          <p>
            A signature requires a case, a finding and its retained evidence.
          </p>
          <Link
            className="text-link"
            href={
              id ? `/incidents/${encodeURIComponent(id)}` : "/investigations"
            }
          >
            <ArrowLeft size={15} />{" "}
            {id ? "Return to case" : "Open investigations"}
          </Link>
        </div>
      </section>
      <Panel title="Evidence matrix" action={<OfflineBadge />}>
        <Blank icon={Fingerprint} title="No diagnostic snapshot loaded">
          Candidate hypotheses, supporting evidence, contradictions and missing
          checks appear together.
        </Blank>
      </Panel>
      <div className="details-list">
        {[
          [
            "Sensitivity challenge",
            "Omit a source or observation to inspect whether the leading hypothesis changes.",
          ],
          [
            "Related incidents",
            "Historical matches require reviewed cases and evidence of a shared failure pattern.",
          ],
        ].map(([name, desc]) => (
          <details key={name}>
            <summary>{name}</summary>
            <p>{desc}</p>
            {name === "Sensitivity challenge" && (
              <button className="control" disabled>
                Challenge finding
              </button>
            )}
          </details>
        ))}
      </div>
    </>
  );
}
export default function Page({ searchParams }: { searchParams: Selection }) {
  return (
    <Suspense fallback={<p role="status">Loading Fault DNA…</p>}>
      <Dna selection={searchParams} />
    </Suspense>
  );
}
