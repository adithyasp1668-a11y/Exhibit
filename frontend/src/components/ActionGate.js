"use client";

import { useState } from "react";
import { ActionGateIcon } from "@/components/Icons";
import { PanelHeading } from "@/components/ui";
import { fmtDateTime } from "@/lib/format";

const STATUS = {
  none: { label: "No action proposed", cls: "bg-[#2c3039] border-[#414754] text-copy" },
  pending: { label: "Needs a dry run", cls: "bg-[#78350f] border-warning text-warning" },
  dry_run_ready: { label: "Dry run passed", cls: "bg-[#1e3a8a] border-accent text-ice" },
  approved: { label: "Approved and run", cls: "bg-[#064e3b] border-positive text-positive" },
  blocked: { label: "Blocked", cls: "bg-[#7f1d1d] border-critical text-critical" },
};

const LOG_TEXT = { dry_run: "Dry run", approved: "Approved", blocked: "Blocked", failed: "Failed" };

// overruled: "rejected" or "corrected" if a reviewer said the diagnosis behind this action is wrong.
export default function ActionGate({ action, simulated, disabled, actionLog = [], overruled = null, onDryRun, onApprove, onRecovery, onBlock }) {
  const [busy, setBusy] = useState(null); // "dry_run" | "approve" | "block"
  const [confirming, setConfirming] = useState(false);
  const [blocking, setBlocking] = useState(false);
  const [blockReason, setBlockReason] = useState("");
  const [error, setError] = useState(null);

  if (!action) return null;

  const check = action.recovery;
  const hasCommand = Boolean(action.command);
  const status = STATUS[action.status] || { label: action.status, cls: STATUS.none.cls };
  const open = hasCommand && action.status !== "approved" && action.status !== "blocked";
  const runnable = open && !overruled && !disabled;

  const run = async (kind, fn) => {
    setBusy(kind);
    setError(null);
    try {
      await fn();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(null);
    }
  };

  const submitBlock = async (e) => {
    e.preventDefault();
    if (!blockReason.trim()) {
      setError("Say why you are blocking this action. It goes in the audit log.");
      return;
    }
    if (await run("block", () => onBlock(action.id, blockReason.trim()))) {
      setBlocking(false);
      setBlockReason("");
    }
  };

  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3.5" aria-labelledby="action-heading">
      <PanelHeading
        icon={<ActionGateIcon className="w-4 h-4" />}
        title={<span id="action-heading">Proposed action</span>}
        hint="Nothing changes in the cluster until it passes a server-side dry run and you approve it."
        right={
          <span className={`ex-badge px-2.5 py-0.5 rounded text-label font-mono font-bold border ${status.cls}`}>
            {status.label}
          </span>
        }
      />

      <div className="ex-panel-flat rounded-lg p-3 space-y-2">
        <p className="text-xs text-foreground">{action.description}</p>
        {hasCommand && (
          <pre className="ex-well rounded p-2.5 font-mono text-xs text-ice whitespace-pre-wrap break-all">
            $ {action.command}
          </pre>
        )}
      </div>

      {action.rejected_reason && (
        <p className="ex-well rounded-lg p-3 text-xs text-warning border border-[#a16207]">
          {action.rejected_reason}. Nothing can be run for this incident; fix it by hand if needed.
        </p>
      )}

      {simulated && action.command?.includes("rollout restart") && open && (
        <p className="text-xs text-warning">A simulated restart creates a new revision. It leaves injected latency in place.</p>
      )}
      {action.status === "approved" && (
        <div className="ex-well p-3 rounded-lg text-xs space-y-2" aria-live="polite">
          {check ? (
            <>
              <p className={check.below_limit ? "text-ice" : "text-warning"}>
                {check.below_limit ? "Three readings below threshold" : "Threshold still reached in this window"}
              </p>
              <p className="text-copy break-words">{check.service} · {check.metric === "error_rate" ? "Error rate" : "p95 latency"} · Limit {check.limit}{check.unit}</p>
              <p className="font-mono">{check.values.map(v => v + check.unit).join(" → ")}</p>
              <p className="text-muted">Last simulator observation · {new Date(check.checked_at).toLocaleString()} · 5 seconds between readings, with traffic. Confirm alert clearance separately.</p>
            </>
          ) : <p className="text-warning">Recovery unverified. Check fresh service metrics and alert status before closing the incident.</p>}
          {simulated && (
            <>
              <p className="text-muted">Check the original latency or error rate alert 12 seconds or more after execution.</p>
              <button type="button" disabled={Boolean(busy) || disabled} className="ex-btn rounded px-3 py-2"
                onClick={() => run("recovery", () => onRecovery(action.id))}>
                {busy === "recovery" ? "Checking…" : "Check recovery"}
              </button>
            </>
          )}
        </div>
      )}
      {action.dry_run_output && (
        <div className="space-y-1">
          <div className="text-caption font-mono text-muted">{action.status === "pending" ? "Dry run failed" : "Dry run output"}</div>
          <pre className="ex-well rounded-lg p-3 font-mono text-caption text-copy whitespace-pre-wrap break-all">
            {action.dry_run_output}
          </pre>
        </div>
      )}

      {action.status === "blocked" && action.block_reason && (
        <p className="text-xs text-critical">
          Blocked{action.blocked_by ? ` by ${action.blocked_by}` : ""}: {action.block_reason}
        </p>
      )}

      {action.status === "approved" && (action.approved_by || action.execution_output) && (
        <div className="space-y-1">
          <div className="text-caption font-mono text-muted">
            Approved{action.approved_by ? ` by ${action.approved_by}` : ""}
            {action.executed_at ? `, ${fmtDateTime(action.executed_at)}` : ""}
          </div>
          {action.execution_output && (
            <pre className="ex-well rounded-lg p-3 font-mono text-caption text-copy whitespace-pre-wrap break-all">
              {action.execution_output}
            </pre>
          )}
        </div>
      )}

      {open && overruled && (
        <p className="ex-well rounded-lg p-3 text-xs text-warning border border-[#a16207]">
          The diagnosis behind this action was {overruled}, so it can&apos;t be run. Accept the diagnosis or rerun the investigation first.
        </p>
      )}

      {open && (!confirming || overruled) && !blocking && (
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={Boolean(busy) || !runnable}
            onClick={() => run("dry_run", () => onDryRun(action.id))}
            className={`ex-btn px-3.5 py-1.5 rounded-md text-xs font-semibold ${
              action.status === "pending" ? "ex-btn-primary" : ""
            }`}
          >
            {busy === "dry_run" ? "Running dry run…" : action.status === "dry_run_ready" ? "Run dry run again" : "Run dry run"}
          </button>

          <button
            type="button"
            disabled={Boolean(busy) || !runnable || action.status !== "dry_run_ready"}
            onClick={() => setConfirming(true)}
            className="ex-btn ex-btn-emerald px-3.5 py-1.5 rounded-md text-xs font-semibold"
            title={action.status !== "dry_run_ready" ? "Run the dry run first" : undefined}
          >
            Approve
          </button>

          <button
            type="button"
            disabled={Boolean(busy) || disabled}
            onClick={() => setBlocking(true)}
            className="ex-btn ex-btn-danger px-3.5 py-1.5 rounded-md text-xs font-semibold sm:ml-auto"
          >
            Block
          </button>
          {runnable && action.status === "pending" && (
            <p className="w-full text-caption font-mono text-muted">Approve unlocks after a passing dry run.</p>
          )}
        </div>
      )}

      {runnable && confirming && (
        <div className="ex-well rounded-lg p-3 space-y-2.5 border border-positive/40" role="alertdialog" aria-labelledby="confirm-run">
          <p id="confirm-run" className="text-xs text-foreground">
            {simulated ? "Run this action on the simulated cluster?" : "Run this command on the configured cluster?"}
          </p>
          <pre className="font-mono text-caption text-ice whitespace-pre-wrap break-all">$ {action.command}</pre>
          <div className="flex gap-2">
            <button
              type="button"
              autoFocus
              disabled={Boolean(busy) || disabled}
              onClick={async () => {
                if (await run("approve", () => onApprove(action.id))) setConfirming(false);
              }}
              className="ex-btn ex-btn-emerald px-3.5 py-1.5 rounded-md text-xs font-semibold"
            >
              {busy === "approve" ? "Running…" : "Approve and run"}
            </button>
            <button type="button" onClick={() => setConfirming(false)} className="ex-btn px-3.5 py-1.5 rounded-md text-xs">
              Cancel
            </button>
          </div>
        </div>
      )}

      {open && blocking && (
        <form onSubmit={submitBlock} className="ex-well rounded-lg p-3 space-y-2.5 border border-critical/40" noValidate>
          <label htmlFor="block-reason" className="block text-xs text-foreground">
            Why block this action?
          </label>
          <input
            id="block-reason"
            autoFocus
            value={blockReason}
            onChange={(e) => setBlockReason(e.target.value)}
            placeholder="e.g. Fault is injected by Chaos Mesh; remove the experiment instead"
            className="ex-well w-full px-3 py-2 rounded-md text-xs text-foreground"
          />
          <div className="flex gap-2">
            <button type="submit" disabled={Boolean(busy) || disabled} className="ex-btn ex-btn-danger px-3.5 py-1.5 rounded-md text-xs font-semibold">
              {busy === "block" ? "Blocking…" : "Block action"}
            </button>
            <button
              type="button"
              onClick={() => {
                setBlocking(false);
                setError(null);
              }}
              className="ex-btn px-3.5 py-1.5 rounded-md text-xs"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className="text-xs font-mono text-critical">
          {error}
        </p>
      )}

      {actionLog.length > 0 && (
        <div className="pt-2 border-t border-line space-y-1.5">
          <div className="text-caption font-mono text-muted">Action audit log</div>
          <ul className="space-y-1">
            {actionLog.map((entry, idx) => (
              <li key={idx} className="text-caption font-mono flex flex-wrap gap-x-2 text-copy">
                <span className="text-muted">{fmtDateTime(entry.timestamp)}</span>
                <span className="font-semibold">{LOG_TEXT[entry.event] || entry.event}</span>
                <span>by {entry.actor}</span>
                {entry.note && <span className="text-muted font-sans">({entry.note})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
