"use client";

import { useState } from "react";
import { ActionGateIcon } from "@/components/Icons";
import { PanelHeading } from "@/components/ui";
import { fmtDateTime } from "@/lib/format";

const STATUS = {
  none: { label: "No action proposed", cls: "bg-[#2c3039] border-[#414754] text-[#cbd2dd]" },
  pending: { label: "Needs a dry run", cls: "bg-[#78350f] border-[#f59e0b] text-[#fde68a]" },
  dry_run_ready: { label: "Dry run passed", cls: "bg-[#1e3a8a] border-[#3b82f6] text-[#93c5fd]" },
  approved: { label: "Approved and run", cls: "bg-[#064e3b] border-[#10b981] text-[#6ee7b7]" },
  blocked: { label: "Blocked", cls: "bg-[#7f1d1d] border-[#ef4444] text-[#fecaca]" },
};

const LOG_TEXT = { dry_run: "Dry run", approved: "Approved", blocked: "Blocked", failed: "Failed" };

// overruled: "rejected" or "corrected" if a reviewer said the diagnosis behind this action is wrong.
export default function ActionGate({ action, actionLog = [], overruled = null, onDryRun, onApprove, onBlock }) {
  const [busy, setBusy] = useState(null); // "dry_run" | "approve" | "block"
  const [confirming, setConfirming] = useState(false);
  const [blocking, setBlocking] = useState(false);
  const [blockReason, setBlockReason] = useState("");
  const [error, setError] = useState(null);

  if (!action) return null;

  const hasCommand = Boolean(action.command);
  const status = STATUS[action.status] || { label: action.status, cls: STATUS.none.cls };
  const open = hasCommand && action.status !== "approved" && action.status !== "blocked";
  const runnable = open && !overruled;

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
    <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-3.5" aria-labelledby="action-heading">
      <PanelHeading
        icon={<ActionGateIcon className="w-4 h-4" />}
        title={<span id="action-heading">Proposed action</span>}
        hint="Nothing changes in the cluster until it passes a server-side dry run and you approve it."
        right={
          <span className={`skeuo-badge px-2.5 py-0.5 rounded text-[10px] font-mono font-bold border ${status.cls}`}>
            {status.label}
          </span>
        }
      />

      <div className="skeuo-panel-flat rounded-lg p-3 space-y-2">
        <p className="text-xs text-[#eceef2]">{action.description}</p>
        {hasCommand && (
          <pre className="skeuo-well rounded p-2.5 font-mono text-xs text-[#93c5fd] overflow-x-auto whitespace-pre">
            $ {action.command}
          </pre>
        )}
      </div>

      {action.rejected_reason && (
        <p className="skeuo-well rounded-lg p-3 text-xs text-[#fde68a] border border-[#a16207]">
          {action.rejected_reason}. Nothing can be run for this incident; fix it by hand if needed.
        </p>
      )}

      {action.dry_run_output && (
        <div className="space-y-1">
          <div className="text-[11px] font-mono text-[#98a0ad]">Dry run output</div>
          <pre className="skeuo-well rounded-lg p-3 font-mono text-[11px] text-[#6ee7b7] whitespace-pre-wrap break-all">
            {action.dry_run_output}
          </pre>
        </div>
      )}

      {action.status === "blocked" && action.block_reason && (
        <p className="text-xs text-[#fecaca]">
          Blocked{action.blocked_by ? ` by ${action.blocked_by}` : ""}: {action.block_reason}
        </p>
      )}

      {action.status === "approved" && (action.approved_by || action.execution_output) && (
        <div className="space-y-1">
          <div className="text-[11px] font-mono text-[#98a0ad]">
            Approved{action.approved_by ? ` by ${action.approved_by}` : ""}
            {action.executed_at ? `, ${fmtDateTime(action.executed_at)}` : ""}
          </div>
          {action.execution_output && (
            <pre className="skeuo-well rounded-lg p-3 font-mono text-[11px] text-[#cbd2dd] whitespace-pre-wrap break-all">
              {action.execution_output}
            </pre>
          )}
        </div>
      )}

      {open && overruled && (
        <p className="skeuo-well rounded-lg p-3 text-xs text-[#fde68a] border border-[#a16207]">
          The diagnosis behind this action was {overruled}, so it can&apos;t be run. Accept the diagnosis or rerun the investigation first.
        </p>
      )}

      {open && (!confirming || overruled) && !blocking && (
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={Boolean(busy) || !runnable}
            onClick={() => run("dry_run", () => onDryRun(action.id))}
            className={`skeuo-btn px-3.5 py-1.5 rounded-md text-xs font-semibold ${
              action.status === "pending" ? "skeuo-btn-primary" : ""
            }`}
          >
            {busy === "dry_run" ? "Running dry run…" : action.status === "dry_run_ready" ? "Run dry run again" : "Run dry run"}
          </button>

          <button
            type="button"
            disabled={Boolean(busy) || !runnable || action.status !== "dry_run_ready"}
            onClick={() => setConfirming(true)}
            className="skeuo-btn skeuo-btn-emerald px-3.5 py-1.5 rounded-md text-xs font-semibold"
            title={action.status !== "dry_run_ready" ? "Run the dry run first" : undefined}
          >
            Approve
          </button>

          <button
            type="button"
            disabled={Boolean(busy)}
            onClick={() => setBlocking(true)}
            className="skeuo-btn skeuo-btn-danger px-3.5 py-1.5 rounded-md text-xs font-semibold sm:ml-auto"
          >
            Block
          </button>
          {runnable && action.status === "pending" && (
            <p className="w-full text-[11px] font-mono text-[#98a0ad]">Approve unlocks after a passing dry run.</p>
          )}
        </div>
      )}

      {runnable && confirming && (
        <div className="skeuo-well rounded-lg p-3 space-y-2.5 border border-[#10b981]/40" role="alertdialog" aria-labelledby="confirm-run">
          <p id="confirm-run" className="text-xs text-[#eceef2]">
            Run this command on the cluster with the scoped remediation account?
          </p>
          <pre className="font-mono text-[11px] text-[#93c5fd] whitespace-pre-wrap break-all">$ {action.command}</pre>
          <div className="flex gap-2">
            <button
              type="button"
              autoFocus
              disabled={Boolean(busy)}
              onClick={async () => {
                if (await run("approve", () => onApprove(action.id))) setConfirming(false);
              }}
              className="skeuo-btn skeuo-btn-emerald px-3.5 py-1.5 rounded-md text-xs font-semibold"
            >
              {busy === "approve" ? "Running…" : "Approve and run"}
            </button>
            <button type="button" onClick={() => setConfirming(false)} className="skeuo-btn px-3.5 py-1.5 rounded-md text-xs">
              Cancel
            </button>
          </div>
        </div>
      )}

      {open && blocking && (
        <form onSubmit={submitBlock} className="skeuo-well rounded-lg p-3 space-y-2.5 border border-[#ef4444]/40" noValidate>
          <label htmlFor="block-reason" className="block text-xs text-[#eceef2]">
            Why block this action?
          </label>
          <input
            id="block-reason"
            autoFocus
            value={blockReason}
            onChange={(e) => setBlockReason(e.target.value)}
            placeholder="e.g. Fault is injected by Chaos Mesh; remove the experiment instead"
            className="skeuo-well w-full px-3 py-2 rounded-md text-xs text-[#eceef2]"
          />
          <div className="flex gap-2">
            <button type="submit" disabled={Boolean(busy)} className="skeuo-btn skeuo-btn-danger px-3.5 py-1.5 rounded-md text-xs font-semibold">
              {busy === "block" ? "Blocking…" : "Block action"}
            </button>
            <button
              type="button"
              onClick={() => {
                setBlocking(false);
                setError(null);
              }}
              className="skeuo-btn px-3.5 py-1.5 rounded-md text-xs"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className="text-xs font-mono text-[#fca5a5]">
          {error}
        </p>
      )}

      {actionLog.length > 0 && (
        <div className="pt-2 border-t border-[#2d323c] space-y-1.5">
          <div className="text-[11px] font-mono text-[#98a0ad]">Action audit log</div>
          <ul className="space-y-1">
            {actionLog.map((entry, idx) => (
              <li key={idx} className="text-[11px] font-mono flex flex-wrap gap-x-2 text-[#cbd2dd]">
                <span className="text-[#98a0ad]">{fmtDateTime(entry.timestamp)}</span>
                <span className="font-semibold">{LOG_TEXT[entry.event] || entry.event}</span>
                <span>by {entry.actor}</span>
                {entry.note && <span className="text-[#98a0ad] font-sans">({entry.note})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
