"use client";

import { IS_MOCK_MODE } from "@/api";

export const STATUS_STYLE = {
  new: { led: "bg-accent", badge: "bg-accent/10 border-accent/30 text-ice", label: "New" },
  investigating: { led: "bg-warning motion-safe:animate-pulse", badge: "bg-warning/10 border-warning/30 text-warning", label: "Investigating" },
  diagnosed: { led: "bg-review", badge: "bg-review/10 border-review/30 text-review", label: "Awaiting review" },
  confirmed: { led: "bg-positive", badge: "bg-positive/10 border-positive/30 text-positive", label: "Confirmed" },
  rejected: { led: "bg-critical", badge: "bg-critical/10 border-critical/30 text-critical", label: "Rejected" },
  failed: { led: "bg-high", badge: "bg-high/10 border-high/30 text-high", label: "Failed" },
};

const SEVERITY_STYLE = {
  critical: "bg-critical/10 border-critical/30 text-critical",
  high: "bg-high/10 border-high/30 text-high",
  warning: "bg-warning/10 border-warning/30 text-warning",
};

export function StatusBadge({ status }) {
  const st = STATUS_STYLE[status] || STATUS_STYLE.new;
  return (
    <span
      className={`ex-badge inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-label font-mono font-bold uppercase border ${st.badge}`}
    >
      <span className={`ex-led ${st.led}`} style={{ width: 6, height: 6 }} aria-hidden="true" />
      {st.label}
    </span>
  );
}

export function SeverityBadge({ severity }) {
  return (
    <span
      className={`ex-badge px-2 py-0.5 rounded text-label font-mono uppercase border ${
        SEVERITY_STYLE[severity] || SEVERITY_STYLE.warning
      }`}
    >
      {severity}
    </span>
  );
}

/** Error panel that says what failed and what to do next. */
export function ErrorNotice({ error, onRetry, className = "" }) {
  if (!error) return null;
  const message = typeof error === "string" ? error : error.message;
  return (
    <div
      role="alert"
      className={`ex-well rounded-lg p-4 text-xs border border-[#7f1d1d] flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${className}`}
    >
      <p className="font-mono text-critical leading-relaxed">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="ex-btn px-3 py-1.5 rounded-md text-xs shrink-0">
          Try again
        </button>
      )}
    </div>
  );
}

export function SampleDataNotice({ children }) {
  return IS_MOCK_MODE ? <Notice>{children}</Notice> : null;
}

export function Notice({ children }) {
  return (
    <div className="ex-well rounded-lg px-3.5 py-2.5 text-xs text-warning border border-[#713f12] flex items-start gap-2.5">
      <span className="ex-led bg-warning mt-1 shrink-0" aria-hidden="true" />
      <p className="leading-relaxed">{children}</p>
    </div>
  );
}

export function PanelHeading({ title, hint, right, icon }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
          {icon}
          {title}
        </h2>
        {hint && <p className="text-xs text-muted mt-0.5">{hint}</p>}
      </div>
      {right}
    </div>
  );
}
