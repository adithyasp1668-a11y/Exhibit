"use client";

import { MetricChart } from "@/components/charts";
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
  metric: { label: "METRIC", Icon: MetricIcon, bg: "bg-[#1e3a8a]", border: "border-[#3b82f6]", text: "text-[#93c5fd]" },
  trace: { label: "TRACE", Icon: TraceIcon, bg: "bg-[#4c1d95]", border: "border-[#8b5cf6]", text: "text-[#c4b5fd]" },
  log: { label: "LOG", Icon: LogIcon, bg: "bg-[#78350f]", border: "border-[#f59e0b]", text: "text-[#fcd34d]" },
  event: { label: "K8S EVENT", Icon: EventIcon, bg: "bg-[#164e63]", border: "border-[#06b6d4]", text: "text-[#67e8f9]" },
  change: { label: "CHANGE", Icon: ChangeIcon, bg: "bg-[#881337]", border: "border-[#f43f5e]", text: "text-[#fda4af]" },
};

function ExhibitIndex({ letters, selectedId, onSelect }) {
  if (!letters?.size) return null;
  return (
    <div className="mt-4 pt-3 border-t border-[#2d323c]">
      <div className="text-[11px] font-mono text-[#98a0ad] mb-2">All exhibits in this case file ({letters.size})</div>
      <div className="flex flex-wrap gap-1.5">
        {[...letters.entries()].map(([id, letter]) => (
          <ExhibitTag key={id} id={id} letter={letter} size="xs" active={selectedId === id} onSelect={onSelect} />
        ))}
      </div>
    </div>
  );
}

export default function ExhibitViewer({ exhibit, letter, loading, error, onClose, letters, selectedId, onSelect }) {
  if (!exhibit && !loading && !error) {
    return (
      <div className="skeuo-panel rounded-xl p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-[#eceef2] tracking-tight">
            Exhibit Viewer
          </h3>
          <span className="text-[11px] font-mono text-[#98a0ad]">None selected</span>
        </div>
        <div className="skeuo-well rounded-lg p-6 text-center">
          <p className="text-xs text-[#98a0ad] leading-relaxed">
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
    <div className="skeuo-panel rounded-xl p-5">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            {letter && (
              <span className="skeuo-badge px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-[#15181c] border border-[#a16207] text-[#fbbf24]">
                Exhibit {letter}
              </span>
            )}
            {exhibit && (
              <span
                className={`skeuo-badge inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[10px] font-mono font-semibold border ${style.bg} ${style.border} ${style.text}`}
              >
                <style.Icon className="w-3.5 h-3.5" />
                {exhibit.id} {style.label}
              </span>
            )}
            {exhibit?.service && (
              <span className="text-xs font-mono text-[#98a0ad]">
                {exhibit.service}
              </span>
            )}
          </div>
          <h3 className="text-sm font-semibold text-[#eceef2]">
            {loading ? "Loading exhibit..." : exhibit?.title || "Exhibit"}
          </h3>
        </div>

        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="skeuo-btn p-1.5 rounded text-xs font-mono"
            aria-label="Close exhibit viewer"
          >
            <CloseIcon className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {loading && (
        <div className="skeuo-well rounded-lg p-6 text-xs font-mono text-[#98a0ad]">
          Fetching exhibit…
        </div>
      )}

      {error && (
        <div className="skeuo-well rounded-lg p-4 text-xs font-mono text-[#f87171] border border-[#7f1d1d]">
          {error}
        </div>
      )}

      {!loading && !error && exhibit && (
        <>
          {exhibit.type === "metric" && <MetricChart exhibit={exhibit} />}

          {exhibit.type === "trace" && (
            <div className="skeuo-well rounded-lg p-3 space-y-2.5">
              <div className="flex items-center justify-between text-[11px] font-mono text-[#98a0ad] pb-2 border-b border-[#232730]">
                <span>Trace ID: {exhibit.trace_id}</span>
                <span>Total: {exhibit.total_duration_ms}ms</span>
              </div>
              {exhibit.spans.map((span) => {
                const leftPct = Math.min(
                  95,
                  Math.round((span.start_ms / exhibit.total_duration_ms) * 100)
                );
                const widthPct = Math.max(
                  4,
                  Math.round((span.duration_ms / exhibit.total_duration_ms) * 100)
                );
                const isSlow = span.status === "slow" || span.status === "error";
                return (
                  <div key={span.span_id} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] font-mono">
                      <span className="text-[#eceef2] truncate">
                        <strong className="text-[#c4b5fd]">{span.service}</strong>{" "}
                        <span className="text-[#98a0ad]">{span.operation}</span>
                      </span>
                      <span className={isSlow ? "text-[#f87171] font-semibold" : "text-[#98a0ad]"}>
                        {span.duration_ms}ms
                      </span>
                    </div>
                    <div className="h-3 bg-[#181a1f] border border-[#2a2e38] rounded-sm relative overflow-hidden">
                      <div
                        className={`h-full ${isSlow ? "bg-[#dc2626]" : "bg-[#2563eb]"}`}
                        style={{ marginLeft: `${leftPct}%`, width: `${widthPct}%` }}
                      />
                    </div>
                    {span.note && (
                      <div className="text-[10px] font-mono text-[#fbbf24]">
                        ↳ {span.note}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {exhibit.type === "log" && (
            <div className="skeuo-well rounded-lg p-3 space-y-2 max-h-80 overflow-y-auto">
              {exhibit.lines.map((line, idx) => (
                <div
                  key={idx}
                  className="p-2 rounded bg-[#16191f] border border-[#262a34] font-mono text-[11px] space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          line.level === "ERROR"
                            ? "bg-[#7f1d1d] text-[#fecaca]"
                            : line.level === "WARN"
                            ? "bg-[#78350f] text-[#fde68a]"
                            : "bg-[#1e3a8a] text-[#bfdbfe]"
                        }`}
                      >
                        {line.level}
                      </span>
                      <span className="text-[#98a0ad]">{line.timestamp}</span>
                      <span className="text-[#60a5fa] truncate">{line.pod}</span>
                    </div>
                    <span className="text-[#98a0ad] shrink-0">×{line.count}</span>
                  </div>
                  <p className="text-[#e2e8f0] break-all">{line.message}</p>
                </div>
              ))}
            </div>
          )}

          {exhibit.type === "event" && (
            <div className="skeuo-well rounded-lg p-3 space-y-2">
              {exhibit.events.map((evt, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded bg-[#16191f] border border-[#262a34] font-mono text-[11px] space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        evt.type === "Warning"
                          ? "bg-[#78350f] text-[#fde68a]"
                          : "bg-[#1e3a8a] text-[#bfdbfe]"
                      }`}
                    >
                      {evt.reason}
                    </span>
                    <span className="text-[#98a0ad]">{evt.time}</span>
                  </div>
                  <div className="text-[#67e8f9]">{evt.object}</div>
                  <div className="text-[#e2e8f0]">{evt.message}</div>
                </div>
              ))}
            </div>
          )}

          {exhibit.type === "change" && (
            <div className="skeuo-well rounded-lg p-3 space-y-2 font-mono text-[11px]">
              <div className="flex items-center justify-between text-[#98a0ad] pb-2 border-b border-[#232730]">
                <span>Revision #{exhibit.revision} · {exhibit.actor}</span>
                <span>{exhibit.timestamp}</span>
              </div>
              {exhibit.diff.map((d, idx) => (
                <div key={idx} className="space-y-1 bg-[#16191f] p-2 rounded border border-[#262a34]">
                  <div className="text-[#eceef2] font-semibold">{d.key}</div>
                  <div className="text-[#f87171]">- {d.before}</div>
                  <div className="text-[#34d399]">+ {d.after}</div>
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
