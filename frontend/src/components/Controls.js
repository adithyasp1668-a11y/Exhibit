"use client";

import { useId, useLayoutEffect, useRef, useState } from "react";

const tones = {
  neutral: "",
  primary: "ex-btn-primary",
  confirm: "ex-btn-emerald",
  danger: "ex-btn-danger",
  caution: "ex-btn-amber",
};

export function Button({ tone = "neutral", busy, disabled, type = "button", className = "", ...props }) {
  return (
    <button {...props} type={type} disabled={disabled || busy} aria-busy={busy}
      className={`ex-btn ${tones[tone]} rounded-md px-3.5 py-2 text-xs ${className}`} />
  );
}

export function Field({ as: Element = "input", className = "", ...props }) {
  return (
    <Element {...props} className={`ex-well w-full min-h-10 px-3 py-2 rounded-md text-base sm:text-sm text-foreground placeholder:text-subtle ${className}`} />
  );
}

export function Panel({ className = "", ...props }) {
  return <div {...props} className={`ex-panel rounded-xl p-5 ${className}`} />;
}

export function Feedback({ children, error = false }) {
  return (
    <div role={error ? "alert" : "status"} className={error ? "text-critical" : "text-copy"}>
      {children && <p className="text-xs rounded-md bg-well px-3 py-2">{children}</p>}
    </div>
  );
}

export function LoadingPanel({ children }) {
  return (
    <Panel role="status" className="space-y-4">
      <p className="font-mono text-caption text-muted">{children}</p>
      <div aria-hidden="true" className="space-y-3 motion-safe:animate-pulse">
        <div className="h-4 w-2/5 rounded bg-edge" />
        <div className="h-3 rounded bg-line" />
        <div className="h-3 w-3/4 rounded bg-line" />
      </div>
    </Panel>
  );
}

export function EmptyState({ title, hint, children }) {
  return (
    <Panel className="text-center space-y-3">
      <div role="status">
        <h2 className="text-sm font-semibold">{title}</h2>
        <p className="mt-1 text-sm text-muted">{hint}</p>
      </div>
      {children}
    </Panel>
  );
}

// Mount only while open. Native modal behavior keeps focus and Escape inside the overlay.
export function Overlay({ label, onDismiss, drawer = false, children }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return (
    <dialog ref={ref} aria-label={label} className={drawer ? "ex-drawer" : "ex-modal"}
      onCancel={(event) => { event.preventDefault(); onDismiss(); }}
      onClick={(event) => { if (event.target === event.currentTarget) onDismiss(); }}>
      <div className="min-w-0">{children}</div>
    </dialog>
  );
}

export function Hint({ label, children }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <span className="relative inline-flex" onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-label={label} aria-describedby={id}
        className="rounded-full size-6 text-ice font-mono hover:bg-raised"
        onMouseEnter={() => setOpen(true)} onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)} onBlur={() => setOpen(false)}
        onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }}>?</button>
      <span id={id} role="tooltip" hidden={!open}
        className="absolute right-0 top-full z-20 w-40 rounded-lg bg-raised border border-edge p-3 text-left font-sans text-xs text-copy shadow-panel">
        {children}
      </span>
    </span>
  );
}

export function Confidence({ value }) {
  const percent = Math.round(Math.max(0, Math.min(1, value || 0)) * 100);
  return (
    <div className="text-caption text-muted font-mono">
      <div className="flex items-center gap-1">
        Confidence <strong className="text-foreground">{percent}%</strong>
        <Hint label="About model confidence">The model estimates how likely this cause is. Missing telemetry caps the score at 65%. Review the evidence before confirming.</Hint>
      </div>
      <div role="meter" aria-label="Model confidence" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={percent} className="h-1.5 rounded-full bg-edge overflow-hidden">
        <div className="ex-meter-fill h-full bg-ice rounded-full" style={{ width: percent + "%" }} />
      </div>
    </div>
  );
}
