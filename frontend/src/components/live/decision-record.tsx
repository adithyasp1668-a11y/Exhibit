"use client";

import Link from "next/link";
import type { IncidentAnalysis, Prevention } from "@/lib/v2/types";
import { v2Api } from "@/lib/v2/client";
import { describeDecision } from "@/lib/v2/decision";
import { describeChange } from "@/lib/v2/helpers";
import { formatUtcTimestamp } from "@/lib/format";
import { useLoad, useSignIn } from "./provider";
import { Problem, Tag } from "./bits";

const incident = (id: string) => `/v2-incidents?incident=${encodeURIComponent(id)}`;

/** The earlier fix that was reused. It still needs its own test and approval here. */
function EarlierFix({ id, reviewer }: { id: string; reviewer: string }) {
  const { data, error } = useLoad(JSON.stringify([reviewer, id]), () => v2Api.resolution(id));
  if (error) return <Problem>{error}</Problem>;
  if (!data) return <p className="quiet-note" role="status">Loading the earlier fix…</p>;
  const change = describeChange(data.change);
  return (
    <div className="trial">
      <strong>{data.cause}</strong>
      <div className="record-lines">
        <div><small>{change.target} before</small><code className="was">{change.before}</code></div>
        <div><small>After</small><code className="now">{change.after}</code></div>
      </div>
      <p className="quiet-note">
        Verified {formatUtcTimestamp(data.verified_at)} with {data.verification_ids.length} check
        {data.verification_ids.length === 1 ? "" : "s"}. Matched {data.times_matched} time{data.times_matched === 1 ? "" : "s"}.
      </p>
      {data.withdrawn_at && (
        <Problem>Withdrawn {formatUtcTimestamp(data.withdrawn_at)}. {data.withdrawn_reason}</Problem>
      )}
      <p className="quiet-note">The earlier approval does not carry over. This change needs its own plan, test and approval.</p>
    </div>
  );
}

export function DecisionRecord({ analysis, prevention }: {
  analysis?: IncidentAnalysis | null;
  prevention?: Prevention[];
}) {
  const { reviewer } = useSignIn();
  const decision = analysis && describeDecision(analysis);
  return (
    <>
      <section className="stack" aria-label="How this was decided">
        <h2>How this was decided</h2>
        {analysis && decision ? (
          <>
            <dl className="facts">
              <div><dt>Decided by</dt><dd>{decision.source}</dd></div>
              <div><dt>AI requests sent</dt><dd>{decision.aiRequests}</dd></div>
              <div><dt>Verified memory</dt><dd><Tag tone={decision.memoryTone}>{decision.memoryLabel}</Tag></dd></div>
            </dl>
            {decision.fallbackReason && (
              <p className="quiet-note">
                {decision.fellBack ? "AI was asked, but its answer was not used" : "AI did not decide"}: {decision.fallbackReason}.
              </p>
            )}
            {analysis.memory_detail && <p className="quiet-note">{analysis.memory_detail}</p>}
            {analysis.resolution_id && reviewer && (
              <EarlierFix id={analysis.resolution_id} reviewer={reviewer.name} />
            )}
            {analysis.previous_incident_id && (
              <Link className="text-link" href={incident(analysis.previous_incident_id)}>Open the earlier incident</Link>
            )}
          </>
        ) : (
          <p className="quiet-note">The server has not reported AI or memory use for this incident.</p>
        )}
      </section>
      {!!prevention?.length && (
        <section>
          <h2>Prevent it next time</h2>
          <ul className="plain-list">
            {prevention.map((item, index) => (
              <li key={index}>
                <span>
                  {item.service}: {item.summary}
                  {item.key && item.expected && <> Expected <code>{item.key}={item.expected}</code>.</>}
                </span>
              </li>
            ))}
          </ul>
          <p className="quiet-note">Advice for your team. Exhibit does not run it.</p>
        </section>
      )}
    </>
  );
}
