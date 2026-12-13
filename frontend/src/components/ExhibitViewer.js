"use client";

import { useState } from "react";
import { queryWindow, spanPosition } from "@/lib/evidence.mjs";
import { MetricChart } from "@/components/charts";
import { Feedback, LoadingPanel } from "@/components/Controls";
import ExhibitTag from "@/components/ExhibitTag";
import {
  ChangeIcon,
  CloseIcon,
  EventIcon,
  LogIcon,
  MetricIcon,
  TraceIcon,
} from "@/components/Icons";

const TYPE_STYLES = {
  metric: { label: "METRIC", Icon: MetricIcon, bg: "bg-[#1e3a8a]", border: "border-accent", text: "text-ice" },
  trace: { label: "TRACE", Icon: TraceIcon, bg: "bg-[#4c1d95]", border: "border-review", text: "text-review" },
  log: { label: "LOG", Icon: LogIcon, bg: "bg-[#78350f]", border: "border-warning", text: "text-[#fcd34d]" },
  event: { label: "K8S EVENT", Icon: EventIcon, bg: "bg-[#164e63]", border: "border-[#06b6d4]", text: "text-[#67e8f9]" },
  change: { label: "CHANGE", Icon: ChangeIcon, bg: "bg-[#881337]", border: "border-[#f43f5e]", text: "text-[#fda4af]" },
};

function ExhibitIndex({ letters, selectedId, onSelect }) {
  if (!letters?.size) return null;
  return (
    <div className="mt-4 pt-3 border-t border-line">
      <div className="text-caption font-mono text-muted mb-2">All exhibits in this case file ({letters.size})</div>
      <div className="flex flex-wrap gap-1.5">
        {[...letters.entries()].map(([id, letter]) => (
          <ExhibitTag key={id} id={id} letter={letter} size="xs" active={selectedId === id} onSelect={onSelect} />
        ))}
      </div>
    </div>
  );
}

export default function ExhibitViewer({ source, onRetry, exhibit, claim, letter, loading, error, onClose, letters, selectedId, onSelect }) {
  const [search, setSearch] = useState("");
  if (!exhibit && !loading && !error) {
    return (
      <div className="ex-panel rounded-xl p-5 [overflow-wrap:anywhere]">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-foreground tracking-tight">
            Exhibit Viewer
          </h3>
          <span className="text-caption font-mono text-muted">None selected</span>
        </div>
        <div className="ex-well rounded-lg p-6 text-center">
          <p className="text-xs text-muted leading-relaxed">
            {letters?.size
              ? "Pick an exhibit tag on a claim, in the log or below to see the log lines, metric window, trace or event behind it."
              : "Exhibits appear here once the investigation has collected evidence."}
          </p>
        </div>
        <ExhibitIndex letters={letters} selectedId={selectedId} onSelect={onSelect} />
      </div>
    );
  }

  const style = TYPE_STYLES[exhibit?.type] || TYPE_STYLES.log;

  return (
    <div className="ex-panel rounded-xl p-5 [overflow-wrap:anywhere]">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            {letter && (
              <span className="ex-badge px-2 py-0.5 rounded text-caption font-mono font-bold bg-well border border-[#a16207] text-warning">
                Exhibit {letter}
              </span>
            )}
            {exhibit && (
              <span
                className={`ex-badge inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-label font-mono font-semibold border ${style.bg} ${style.border} ${style.text}`}
              >
                <style.Icon className="w-3.5 h-3.5" />
                {exhibit.id} {style.label}
              </span>
            )}
            {exhibit?.service && (
              <span className="text-xs font-mono text-muted">
                {exhibit.service}
              </span>
            )}
          </div>
          <h3 className="text-sm font-semibold text-foreground">
            {loading ? "Loading exhibit..." : exhibit?.title || "Exhibit"}
          </h3>
        </div>

        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="ex-btn p-1.5 rounded text-xs font-mono"
            aria-label="Close exhibit viewer"
          >
            <CloseIcon className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      <div className="mb-3 text-xs text-muted space-y-1">
        {source ? (
          <>
            <p className="font-mono text-ice">Step {source.step} · {source.tool}</p>
            {source.args?.start && source.args?.end && <p>Query window · {queryWindow(source.args.start, source.args.end)}</p>}
            <p>{source.summary}</p>
          </>
        ) : <p className="text-warning">No matching tool step recorded for {selectedId}.</p>}
      </div>
      {claim && (
        <div className="mb-3 rounded-lg border-l-2 border-ice bg-accent/10 p-3 [overflow-wrap:anywhere]">
          <p className="text-xs font-mono text-ice">{claim.label ? claim.label : <>Cause #{claim.rank} · Claim {claim.number}</>}</p>
          <p className="mt-1 text-sm text-copy">{claim.text}</p>
        </div>
      )}
      {loading && (
        <LoadingPanel>Fetching exhibit…</LoadingPanel>
      )}

      {error && (
        <div className="space-y-2">
          <Feedback error>{error}</Feedback>
          <button type="button" className="ex-btn rounded-md text-xs px-3 py-2" onClick={onRetry}>Retry {selectedId}</button>
        </div>
      )}

      {!loading && !error && exhibit && (
        <>
          {exhibit.type === "metric" && <MetricChart exhibit={exhibit} />}

          {exhibit.type === "trace" && (
            <div className="ex-well rounded-lg p-3 space-y-2.5">
              <div className="flex flex-wrap items-center gap-2 justify-between text-caption font-mono text-muted pb-2 border-b border-[#232730]">
                <span>Trace ID: {exhibit.trace_id}</span>
                <span>Total: {exhibit.total_duration_ms}ms</span>
              </div>
              {exhibit.spans.map((span) => {
                const position = spanPosition(span, exhibit.total_duration_ms);
                const isSlow = span.status === "slow" || span.status === "error";
                return (
                  <div key={span.span_id} className="space-y-1">
                    <div className="flex items-center justify-between text-caption font-mono">
                      <span className="text-foreground min-w-0 pr-2">
                        <strong className="text-review">{span.service}</strong>{" "}
                        <span className="block text-muted">{span.operation}</span>
                      </span>
                      <span className={isSlow ? "shrink-0 whitespace-nowrap text-critical font-semibold" : "shrink-0 whitespace-nowrap text-muted"}>
                        {span.duration_ms}ms
                      </span>
                    </div>
                    <p className="text-xs text-muted">Span {span.span_id} · {span.status} · Start +{span.start_ms} ms{Number.isFinite(span.self_ms) && " · Self " + span.self_ms + " ms"}</p>
                    {position ? <div className="h-3 bg-[#181a1f] border border-[#2a2e38] rounded-sm relative overflow-hidden">
                      <div
                        className={`h-full ${isSlow ? "bg-[#dc2626]" : "bg-[#2563eb]"}`}
                        style={{ marginLeft: `${position.left}%`, width: `${position.width}%` }}
                      />
                    </div>
                    : <p className="text-xs text-warning">Timing outside the recorded trace or unavailable.</p>}
                    {span.note && (
                      <div className="text-label font-mono text-warning">
                        ↳ {span.note}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {exhibit.type === "log" && (
            <div className="ex-well rounded-lg p-3 space-y-2 max-h-80 overflow-y-auto">
              <label className="block text-xs text-muted">Search saved log patterns
                <input type="search" value={search} onChange={e => setSearch(e.target.value)}
                  className="mt-2 mb-1 w-full rounded border border-line bg-well p-2 text-copy" placeholder="Message, pod or level" />
              </label>
              <div className="text-xs text-muted space-y-1">
                <p role="status">{exhibit.lines.filter(line => matchesLine(line, search)).length} of {exhibit.lines.length} saved patterns · Times in UTC</p>
                <details>
                  <summary className="cursor-pointer text-ice">How logs are grouped</summary>
                  <p className="mt-1">The collector groups matching redacted messages by pod. Counts include repeats. Times show the first and last sightings. Up to 15 patterns are saved, with 400 characters per message.</p>
                </details>
              </div>
              {!exhibit.lines.some(line => matchesLine(line, search)) && <p role="status" className="text-xs text-warning">No matching patterns.</p>}
              {exhibit.lines.map((line, idx) => matchesLine(line, search) && (
                <div
                  key={idx}
                  className="p-2 rounded bg-[#16191f] border border-line font-mono text-caption space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`px-1.5 py-0.5 rounded text-label font-bold ${
                          line.level === "ERROR"
                            ? "bg-[#7f1d1d] text-critical"
                            : line.level === "WARN"
                            ? "bg-[#78350f] text-warning"
                            : "bg-[#1e3a8a] text-[#bfdbfe]"
                        }`}
                      >
                        {line.level}
                      </span>
                      <span className="text-muted">#{idx + 1} · {line.timestamp}</span>
                      <span className="text-ice">{line.pod}</span>
                    </div>
                    <span className="text-muted shrink-0">×{line.count}</span>
                  </div>
                  <p className="text-[#e2e8f0] whitespace-pre-wrap break-words">{line.message}</p>
                  {line.message?.length >= 400 && <p className="text-warning">Message may be truncated.</p>}
                </div>
              ))}
            </div>
          )}

          {exhibit.type === "event" && (
            <div className="ex-well rounded-lg p-3 space-y-2">
              {exhibit.events.map((evt, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded bg-[#16191f] border border-line font-mono text-caption space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`px-1.5 py-0.5 rounded text-label font-bold ${
                        evt.type === "Warning"
                          ? "bg-[#78350f] text-warning"
                          : "bg-[#1e3a8a] text-[#bfdbfe]"
                      }`}
                    >
                      {evt.type} · {evt.reason}
                    </span>
                    <span className="text-muted">{evt.time}</span>
                  </div>
                  <div className="text-[#67e8f9]">{evt.object}</div>
                  <div className="text-[#e2e8f0]">{evt.message}</div>
                </div>
              ))}
            </div>
          )}

          {exhibit.type === "change" && (
            <div className="ex-well rounded-lg p-3 space-y-2 font-mono text-caption">
              <div className="flex items-center justify-between text-muted pb-2 border-b border-[#232730]">
                <span>Revision #{exhibit.revision} · {exhibit.actor}</span>
                <span>{exhibit.timestamp}</span>
              </div>
              {exhibit.diff.map((d, idx) => (
                <div key={idx} className="space-y-1 bg-[#16191f] p-2 rounded border border-line">
                  <div className="text-foreground font-semibold">{d.key}</div>
                  <div className="text-[#f87171]">Before · {d.before ?? "Unavailable"}</div>
                  <div className="text-[#34d399]">After · {d.after ?? "Unavailable"}</div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
      <ExhibitIndex letters={letters} selectedId={selectedId} onSelect={onSelect} />
    </div>
  );
}

function matchesLine(line, query) {
  return [line.message, line.level, line.pod, line.timestamp].join(" ").toLowerCase().includes(query.trim().toLowerCase());
}
