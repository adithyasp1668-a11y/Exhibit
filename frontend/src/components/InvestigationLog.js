"use client";

import ExhibitTag from "@/components/ExhibitTag";
import { PanelHeading } from "@/components/ui";

function ToolEntry({ entry, letters, selectedExhibitId, onSelectExhibit }) {
  const unavailable = entry.status === "unavailable";
  return (
    <li
      className={`p-2.5 rounded border space-y-1.5 ${
        unavailable ? "bg-[#221416] border-[#5b2328]" : "bg-[#16191f] border-line"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-caption font-mono">
        <span className={`font-semibold break-all ${unavailable ? "text-critical" : "text-ice"}`}>
          <span className="text-subtle">#{entry.step}</span> {entry.tool}(
          <span className="text-muted font-normal">
            {Object.entries(entry.args || {})
              .map(([k, v]) => `${k}=${v}`)
              .join(", ")}
          </span>
          )
        </span>
        <span className={unavailable ? "text-critical" : "text-muted"}>
          {unavailable ? "unavailable" : `${entry.duration_ms}ms`}
        </span>
      </div>
      <p className="text-xs text-copy">{entry.summary}</p>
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
        Attempt {entry.attempt} of {entry.max_attempts}: not enough proof yet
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

export default function InvestigationLog({ entries = [], streaming, letters, selectedExhibitId, onSelectExhibit, error }) {
  const tools = entries.filter((e) => e.kind !== "attempt" && e.kind !== "fallback").length;
  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3" aria-labelledby="log-heading">
      <PanelHeading
        title={<span id="log-heading">Investigation log</span>}
        hint="Each tool call Gemini made, and what it returned."
        right={
          <div className="flex items-center gap-2 text-caption font-mono text-muted" aria-live="polite">
            <span className={`ex-led ${streaming ? "bg-warning motion-safe:animate-pulse" : "bg-positive"}`} />
            <span>{streaming ? "Live" : `${tools} tool call${tools === 1 ? "" : "s"}`}</span>
          </div>
        }
      />

      {error && <p className="text-xs font-mono text-critical">{error}</p>}

      {!entries.length ? (
        <div className="ex-well rounded-lg p-4 text-xs text-muted">
          {streaming
            ? "Waiting for the first tool call…"
            : "Nothing collected yet. Start the investigation to let Gemini fetch metrics, traces, logs, events and recent changes for this alert."}
        </div>
      ) : (
        <ol className="ex-steps ex-well rounded-lg p-3 space-y-2.5" aria-live="polite">
          {entries.map((entry) =>
            entry.kind === "attempt" ? (
              <AttemptEntry key={entry.step} entry={entry} />
            ) : entry.kind === "fallback" ? (
              <FallbackEntry key={entry.step} entry={entry} />
            ) : (
              <ToolEntry
                key={entry.step}
                entry={entry}
                letters={letters}
                selectedExhibitId={selectedExhibitId}
                onSelectExhibit={onSelectExhibit}
              />
            )
          )}
          {streaming && (
            <li className="px-2.5 py-2 rounded border border-line bg-[#16191f] text-caption font-mono text-muted">
              Gemini is working…
            </li>
          )}
        </ol>
      )}
    </section>
  );
}
