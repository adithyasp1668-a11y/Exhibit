"use client";

import { useState } from "react";
import { getAuditSummary } from "@/api";
import { fmtDateTime } from "@/lib/format";

export default function CaseAudit({ id }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function read() {
    setBusy(true);
    setError("");
    try {
      setRows(await getAuditSummary(id));
    } catch {
      setError("Audit history unavailable. Check the connection and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="ex-panel rounded-xl p-4 space-y-3" aria-label="Case audit">
      <div className="flex flex-wrap gap-2 items-center justify-between">
        <h3 className="text-sm font-semibold">Case audit</h3>
        <button type="button" className="ex-btn px-3 py-2 rounded-md text-xs" disabled={busy} onClick={read}>
          {busy ? "Loading…" : rows ? "Refresh audit" : "Load audit"}
        </button>
      </div>
      {error && <p role="alert" className="text-xs text-warning">{error}</p>}
      {rows && !error && (
        <>
          <p role="status" className="text-xs text-muted">{rows.length} saved events · Newest first</p>
          <ol className="space-y-2 max-h-72 overflow-auto">
            {[...rows].reverse().map(row => (
              <li key={row.id} className="ex-well rounded-lg p-3 flex flex-wrap justify-between gap-2 text-xs">
                <span className="capitalize">{row.event.replaceAll("_", " ")}{row.actor && <span className="text-ice normal-case"> · {row.actor}</span>}</span>
                <time dateTime={row.timestamp} className="font-mono text-muted">{fmtDateTime(row.timestamp)}</time>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
