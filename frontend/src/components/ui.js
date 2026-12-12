"use client";

import { IS_MOCK_MODE } from "@/api";

export const STATUS_STYLE = {
  new: { led: "bg-[#3b82f6]", badge: "bg-[#1e3a8a] border-[#3b82f6] text-[#93c5fd]", label: "New" },
  investigating: { led: "bg-[#f59e0b] animate-pulse", badge: "bg-[#78350f] border-[#f59e0b] text-[#fde68a]", label: "Investigating" },
  diagnosed: { led: "bg-[#8b5cf6]", badge: "bg-[#4c1d95] border-[#8b5cf6] text-[#c4b5fd]", label: "Awaiting review" },
  confirmed: { led: "bg-[#10b981]", badge: "bg-[#064e3b] border-[#10b981] text-[#6ee7b7]", label: "Confirmed" },
  rejected: { led: "bg-[#ef4444]", badge: "bg-[#7f1d1d] border-[#ef4444] text-[#fecaca]", label: "Rejected" },
  failed: { led: "bg-[#f97316]", badge: "bg-[#7c2d12] border-[#f97316] text-[#fed7aa]", label: "Failed" },
};

const SEVERITY_STYLE = {
  critical: "bg-[#7f1d1d] border-[#ef4444] text-[#fecaca]",
  high: "bg-[#7c2d12] border-[#f97316] text-[#fed7aa]",
  warning: "bg-[#713f12] border-[#eab308] text-[#fef08a]",
};

export function StatusBadge({ status }) {
  const st = STATUS_STYLE[status] || STATUS_STYLE.new;
  return (
    <span
      className={`skeuo-badge inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase border ${st.badge}`}
    >
      <span className={`skeuo-led ${st.led}`} style={{ width: 6, height: 6 }} aria-hidden="true" />
      {st.label}
    </span>
  );
}

export function SeverityBadge({ severity }) {
  return (
    <span
      className={`skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono uppercase border ${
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
      className={`skeuo-well rounded-lg p-4 text-xs border border-[#7f1d1d] flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${className}`}
    >
      <p className="font-mono text-[#fca5a5] leading-relaxed">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="skeuo-btn px-3 py-1.5 rounded-md text-xs shrink-0">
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
    <div className="skeuo-well rounded-lg px-3.5 py-2.5 text-xs text-[#fde68a] border border-[#713f12] flex items-start gap-2.5">
      <span className="skeuo-led bg-[#f59e0b] mt-1 shrink-0" aria-hidden="true" />
      <p className="leading-relaxed">{children}</p>
    </div>
  );
}

export function PanelHeading({ title, hint, right, icon }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2 className="text-sm font-semibold text-[#eceef2] flex items-center gap-2">
          {icon}
          {title}
        </h2>
        {hint && <p className="text-xs text-[#98a0ad] mt-0.5">{hint}</p>}
      </div>
      {right}
    </div>
  );
}
