"use client";

import ExhibitTag from "@/components/ExhibitTag";
import { useEffect, useState } from "react";
import { IS_MOCK_MODE } from "@/api";
import { activityStats } from "@/lib/activity.mjs";

function ToolEntry({ entry, letters, selectedExhibitId, onSelectExhibit }) {
  const unavailable = entry.status && entry.status !== "ok";
  return (
    <li
      className={`p-2.5 rounded border space-y-1.5 ${
        unavailable ? "bg-[#221416] border-[#5b2328]" : "bg-[#16191f] border-line"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-caption font-mono">
        <span className={`font-semibold break-all ${unavailable ? "text-critical" : "text-ice"}`}>
          <span className="text-subtle">#{entry.step}</span> {entry.tool}
        </span>
        <span className={unavailable ? "text-critical" : "text-muted"}>
          {unavailable && <strong>{entry.status.replaceAll("_", " ")} · </strong>}
          {Number.isFinite(entry.duration_ms) ? entry.duration_ms + " ms" : "Time unavailable"}
        </span>
      </div>
      <p className="text-sm text-copy">{entry.summary}</p>
      {Object.keys(entry.args ?? {}).length > 0 && (
        <details className="text-xs text-muted">
          <summary className="cursor-pointer py-1">Request parameters</summary>
          <pre className="whitespace-pre-wrap break-all mt-1">{JSON.stringify(entry.args, null, 2)}</pre>
        </details>
      )}
      {entry.exhibits?.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-0.5">
          {entry.exhibits.map((exId) => (
            <ExhibitTag
              key={exId}
              id={exId}
              letter={letters.get(exId)}
              size="xs"
              active={selectedExhibitId === exId}
              onSelect={onSelectExhibit}
            />
          ))}
        </div>
      )}
    </li>
  );
}

function AttemptEntry({ entry }) {
  return (
    <li className="px-2.5 py-2 rounded border border-dashed border-warning/50 bg-[#211b10] text-xs">
      <div className="font-mono text-caption font-semibold text-warning">
        Evidence attempt {entry.attempt} of {entry.max_attempts}
      </div>
      <p className="text-[#e5d5ad] mt-0.5">{entry.summary}</p>
    </li>
  );
}

/** The configured model did not answer, so another one took over. Worth showing: it changes who made the diagnosis. */
function FallbackEntry({ entry }) {
  return (
    <li className="px-2.5 py-2 rounded border border-dashed border-subtle/60 bg-[#181c24] text-xs">
      <div className="font-mono text-caption font-semibold text-copy">Switched to {entry.tool}</div>
      <p className="text-muted mt-0.5">{entry.summary}</p>
    </li>
  );
}

function WatchTime() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const timer = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="text-xs font-mono text-muted">Watching for {seconds}s</span>;
}

export default function InvestigationLog({ entries = [], streaming, starting, status, metrics, letters, selectedExhibitId, onSelectExhibit, error }) {
  const stats = activityStats(entries);
  const watching = streaming && !error;
  const state = error ? "Interrupted" : starting ? "Starting" : watching ? "Following" :
    status === "new" ? "Ready" : status === "failed" ? "Failed" : status === "investigating" ? "Updating" : "Recorded";
  const limit = metrics?.max_attempts ?? stats.limit;
  const attempt = metrics?.attempts ?? (entries.length || watching ? stats.attempt : 0);
  const latest = entries.at(-1);

  return (
    <section id="activity" tabIndex={-1} aria-labelledby="log-heading" className="ex-panel rounded-xl p-4 sm:p-5 space-y-4 [overflow-wrap:anywhere]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="log-heading" className="font-semibold text-foreground">Investigation activity</h2>
          <p className="text-xs text-muted">{IS_MOCK_MODE ? "Simulated activity" : metrics?.model || "Gemini"} · Latest event first</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {watching && <WatchTime />}
          <span className={`ex-led ${error ? "bg-critical" : watching ? "bg-ice motion-safe:animate-pulse" : "bg-subtle"}`} />
          {state}
        </div>
      </div>
      <div className="ex-well grid grid-cols-2 sm:grid-cols-4 gap-3 p-3 rounded-lg">
        {[
          ["Tool calls", stats.calls],
          ["Exhibits", stats.exhibits],
          ["Attempt", limit ? attempt + " / " + limit : attempt || "—"],
          ["API retries", metrics?.retries ?? stats.retries],
        ].map(([label, value]) => (
          <div key={label}>
            <p className="text-xs text-muted">{label}</p>
            <p className="font-mono text-lg text-foreground">{value}</p>
          </div>
        ))}
      </div>
      <p role="status" className="sr-only">{state} {latest && `Step ${latest.step}. ${latest.summary}`}</p>
      {error && <p role="alert" className="text-sm text-critical">{error}</p>}
      {stats.issues > 0 && <p className="text-warning text-sm">{stats.issues} tool {stats.issues === 1 ? "request" : "requests"} failed. Evidence may be incomplete.</p>}
      {!entries.length && !error && (
        <p className="text-sm text-muted">{watching || starting ? "Waiting for the first result…" :
          status === "new" ? "Start the investigation to see tool results here." : "No tool activity recorded."}</p>
      )}
      {entries.length > 0 && (
        <ol className="ex-steps space-y-2.5 max-h-[28rem] overflow-y-auto overscroll-contain p-1" aria-label="Activity events">
          {[...entries].reverse().map(entry =>
            entry.kind === "retry" ? (
              <li key={entry.step} className="rounded-lg border border-warning/40 bg-warning/5 p-3 text-xs">
                <p className="font-mono text-warning">{entry.tool} · Retry delay {entry.retry_delay_s}s</p>
                <p className="mt-1 text-copy">{entry.summary}</p>
              </li>
            ) : entry.kind === "attempt" ? (
              <AttemptEntry key={entry.step} entry={entry} />
            ) : entry.kind === "fallback" ? (
              <FallbackEntry key={entry.step} entry={entry} />
            ) : (
              <ToolEntry key={entry.step} entry={entry} letters={letters}
                selectedExhibitId={selectedExhibitId} onSelectExhibit={onSelectExhibit} />
            )
          )}
        </ol>
      )}
    </section>
  );
}
