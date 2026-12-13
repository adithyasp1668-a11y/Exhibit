"use client";

import { useState } from "react";
import { evidenceSources } from "@/lib/evidence.mjs";
import { Confidence } from "@/components/Controls";
import ExhibitTag from "@/components/ExhibitTag";
import { claimEvidence, reviewLabel, uncertainty } from "@/lib/findings.mjs";

const labels = {
  latency: "Latency", pod_crash: "Pod crash", oom: "Out of memory", bad_config: "Configuration",
  cpu_saturation: "CPU saturation", downstream_cascade: "Downstream symptom",
};

export default function RankedCauses({ incident, letters, selectedId, context, onPreview, onInspect }) {
  const [rank, setRank] = useState(1);
  const sources = evidenceSources(incident.tool_log);
  const rows = incident.causes.map(cause => ({ cause, ...claimEvidence(cause, sources) }));
  const active = rows.find(row => row.cause.rank === rank) ?? rows[0];
  const { cause, claims, count, distinct } = active;
  const limits = uncertainty(incident, active);
  return (
    <div className="space-y-3 [overflow-wrap:anywhere]">
      <div role="group" aria-label="Compare ranked causes" className="space-y-2">
        {rows.map(row => (
          <button key={row.cause.rank} type="button" aria-pressed={active === row}
            aria-controls="cause-details"
            onClick={() => {
              setRank(row.cause.rank);
              onPreview(row.first?.ids[0] ?? null, row.first);
            }}
            className="flex w-full gap-3 items-center rounded-xl border border-line bg-surface p-3 text-left hover:border-strong aria-pressed:border-accent aria-pressed:bg-accent/10 transition-colors">
            <span className="text-ice text-sm font-mono">#{row.cause.rank}</span>
            <span className="flex-1 min-w-0">
              <span className="block text-sm font-semibold">{row.cause.service}</span>
              <span className="text-xs text-muted">{labels[row.cause.cause_type] || row.cause.cause_type} · {row.count}/{row.claims.length} claims cited</span>
            </span>
            <span className="text-right font-mono text-sm">
              {Math.round(row.cause.confidence * 100)}%
              <span className="block text-xs text-muted">Model</span>
            </span>
          </button>
        ))}
      </div>
      <article id="cause-details" aria-label={`Cause ${cause.rank} details`} className="ex-panel rounded-xl p-4 sm:p-5 space-y-4">
        <div aria-live="polite" className="space-y-2">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h3 className="font-semibold text-sm">{cause.rank === 1 ? "Leading diagnosis" : "Alternative #" + cause.rank}</h3>
            <span className="text-xs text-review">{cause.rank === 1 ? reviewLabel(incident) : "For comparison"}</span>
          </div>
          <p className="text-sm leading-relaxed text-copy">{cause.summary}</p>
        </div>
        <Confidence value={cause.confidence} />
        <section aria-label="Confidence limits" aria-live="polite"
          className="rounded-lg bg-well border border-line p-3 space-y-2 text-xs leading-relaxed text-copy">
          <h4 className={limits.needsReview ? "font-semibold text-warning" : "font-semibold text-ice"}>
            {limits.needsReview ? "Investigate further" : "Review the cited evidence"}
          </h4>
          <p>{limits.title}</p>
          {limits.note && <p className="text-muted">{limits.note}</p>}
          {limits.limited && <p className="text-warning">Missing telemetry limits the model score to 65%.</p>}
          {!!limits.tools.length && <p>Unavailable tools · {limits.tools.join(", ")}</p>}
          {!!limits.gaps.length && (
            <div>
              <h5 className="font-semibold">Open questions for this case</h5>
              <ul className="list-disc pl-4 space-y-1">
                {limits.gaps.map(gap => <li key={gap}>{gap}</li>)}
              </ul>
            </div>
          )}
          {count < claims.length && <p>Check the hypotheses below against additional evidence.</p>}
        </section>
        <div className="border-t border-line pt-3 flex flex-wrap gap-3 text-xs text-muted">
          <span>{distinct} unique {distinct === 1 ? "exhibit" : "exhibits"}</span>
          <span className={count < claims.length ? "text-warning" : ""}>{claims.length - count} {claims.length - count === 1 ? "hypothesis" : "hypotheses"}</span>
        </div>
        {!claims.length && <p className="text-warning text-sm">No claims were supplied for this diagnosis.</p>}
        {claims.map(row => {
          const focused = context?.rank === row.rank && context?.number === row.number && row.ids.includes(selectedId);
          return (
            <section key={row.number} aria-label={`Claim ${row.number}`}
              className={`rounded-lg border p-3 space-y-2 ${focused ? "border-ice bg-accent/10" : "border-line bg-well"}`}>
              <div className="flex justify-between flex-wrap gap-2 text-xs font-mono">
                <span className={row.cited ? "text-ice" : "text-warning"}>Claim {row.number} · {row.cited ? "Cited" : "Hypothesis"}</span>
                {focused && <span className="text-muted">Selected · {selectedId}</span>}
              </div>
              <p className="text-sm text-copy">{row.text}</p>
              {row.issue && <p className="text-xs text-warning">Needs review · {row.issue}</p>}
              {row.overlap && <p className="text-xs text-warning">{row.overlap}</p>}
              {!row.ids.length && !row.issue && <p className="text-xs text-warning">No exhibit cited. This claim needs evidence.</p>}
              {row.ids.map(id => {
                const source = sources.get(id);
                return (
                  <div className="flex flex-wrap items-center gap-2 text-xs" key={id}>
                    <ExhibitTag id={id} letter={letters.get(id)} active={focused && selectedId === id}
                      onSelect={() => onInspect(id, row)} />
                    <span className="text-muted font-mono">{source ? `Step ${source.step} · ${source.tool}` : "No matching tool step"}</span>
                  </div>
                );
              })}
            </section>
          );
        })}
      </article>
    </div>
  );
}
