"use client";

import Link from "next/link";
import type { IncidentAnalysis, Prevention } from "@/lib/v2/types";
import { v2Api } from "@/lib/v2/client";
import { formatUtcTimestamp } from "@/lib/format";
import { useLoad, useSignIn } from "./provider";
import { Problem } from "./bits";

export function DecisionRecord({ analysis, prevention }: { analysis?: IncidentAnalysis | null; prevention?: Prevention[] }) {
  const { reviewer } = useSignIn();
  const resolutionId = analysis?.resolution_id;
  const previous = useLoad(resolutionId && reviewer ? JSON.stringify([reviewer.name, resolutionId]) : null,
    () => v2Api.resolution(resolutionId!));
  const resolution = previous.data;
  return <section className="stack" aria-label="Investigation record">
    <h3>Investigation record</h3>
    {analysis ? <>
      <p>Decision source: {analysis.decision_source}. Model requests: {analysis.model_requests ?? "unreported"}.
        {analysis.provider && ` Provider: ${analysis.provider}.`} {analysis.model && `Model: ${analysis.model}.`}</p>
      {analysis.fallback_reason && <p>Fallback reason: {analysis.fallback_reason}</p>}
      <p>Verified memory: {analysis.memory}. {analysis.memory_detail}</p>
      {analysis.previous_incident_id && <Link href={`/v2-incidents?incident=${encodeURIComponent(analysis.previous_incident_id)}`}>Inspect previous incident</Link>}
    </> : <p>Model request count and verified memory use have not been reported.</p>}
    <Problem>{previous.error}</Problem>
    {resolution && <p>{resolution.cause} · Verified {formatUtcTimestamp(resolution.verified_at)} ·
      {resolution.withdrawn_at ? ` Withdrawn: ${resolution.withdrawn_reason}` : ` Matched ${resolution.times_matched} times`}</p>}
    {!!prevention?.length && <><h3>Prevention advice</h3><ul>{prevention.map((p, i) =>
      <li key={i}>{p.service} · {p.summary}</li>)}</ul></>}
  </section>;
}
