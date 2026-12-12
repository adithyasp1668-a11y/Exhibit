"use client";

import { useState } from "react";
import { getExhibit } from "@/api";
import { CloseIcon } from "@/components/Icons";

function buildPostmortemMarkdown(incident) {
  const top = incident?.causes?.[0];
  const lines = [
    `# Postmortem: ${incident.alert_name} (${incident.id})`,
    "",
    `- **Status:** ${incident.status}`,
    `- **Alerting Service:** \`${incident.service}\``,
    `- **Metric / Threshold:** \`${incident.metric}\` (${incident.threshold})`,
    `- **Fired At:** ${incident.firing_time}`,
    incident.runbook_used ? `- **Runbook Applied:** ${incident.runbook_used}` : null,
    "",
    "## Root Cause",
    top
      ? `**#${top.rank} ${top.service} (${top.cause_type}) — ${Math.round(top.confidence * 100)}% confidence**\n\n${top.summary}`
      : "_Pending diagnosis._",
    "",
    "## Evidence & Claims",
    ...(top?.claims || []).map(
      (c) =>
        `- **[${c.status === "supported" ? "SUPPORTED" : "HYPOTHESIS"}]** ${c.text}${
          c.exhibits?.length ? ` (${c.exhibits.join(", ")})` : ""
        }`
    ),
    "",
    "## Timeline",
    ...(incident.timeline || []).map(
      (t) => `- \`${t.time}\` — ${t.text}${t.exhibits?.length ? ` [${t.exhibits.join(", ")}]` : ""}`
    ),
    "",
    "## Remediation & Human Review",
    incident.proposed_action
      ? `- **Proposed Action:** ${incident.proposed_action.description} (status: \`${incident.proposed_action.status}\`)`
      : "- **Proposed Action:** None",
    ...(incident.reviews || []).map(
      (r) => `- **Review (${r.decision})** by \`${r.reviewer}\` at ${r.timestamp}: ${r.reason}`
    ),
  ];
  return lines.filter((l) => l !== null).join("\n");
}

/** Downloads the full case file (JSON) or previews/exports an executive Postmortem (Markdown). */
export default function CaseFileButton({ incident, letters }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [showPostmortem, setShowPostmortem] = useState(false);
  const [copied, setCopied] = useState(false);

  const downloadJson = async () => {
    setBusy(true);
    setError(null);
    try {
      const ids = [...letters.keys()];
      const exhibits = await Promise.all(
        ids.map((id) =>
          getExhibit(id)
            .then((ex) => ({ letter: letters.get(id), ...ex }))
            .catch(() => ({ id, letter: letters.get(id), missing: true }))
        )
      );
      const caseFile = { exported_at: new Date().toISOString(), ...incident, exhibits };
      const blob = new Blob([JSON.stringify(caseFile, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${incident.id}-case-file.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const md = buildPostmortemMarkdown(incident);

  const downloadMarkdown = () => {
    const blob = new Blob([md], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${incident.id}-postmortem.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(md);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const disabled = !incident.causes?.length;

  return (
    <>
      <span className="inline-flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setShowPostmortem(true)}
          disabled={disabled}
          className="skeuo-btn px-3 py-1.5 rounded-md text-xs font-semibold"
          title={disabled ? "Available once there is a diagnosis" : "Preview and export Markdown postmortem"}
        >
          Postmortem (.md)
        </button>
        <button
          type="button"
          onClick={downloadJson}
          disabled={busy || disabled}
          className="skeuo-btn px-3 py-1.5 rounded-md text-xs font-semibold"
          title={disabled ? "Available once there is a diagnosis" : undefined}
        >
          {busy ? "Preparing…" : "Case JSON"}
        </button>
        {error && <span className="text-[11px] font-mono text-[#fca5a5]">{error}</span>}
      </span>

      {showPostmortem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
          <div
            role="dialog"
            aria-label="Postmortem report"
            className="skeuo-panel rounded-2xl w-full max-w-2xl max-h-[85vh] flex flex-col p-5 space-y-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[#eceef2]">
                  Executive Postmortem Report ({incident.id})
                </h2>
                <p className="text-[11px] text-[#9aa2b1]">
                  Evidence-backed Markdown summary ready for Slack, Notion, or GitHub.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowPostmortem(false)}
                className="skeuo-btn p-1.5 rounded-md"
                aria-label="Close postmortem modal"
              >
                <CloseIcon className="w-4 h-4" />
              </button>
            </div>

            <pre className="skeuo-well rounded-xl p-4 text-xs font-mono text-[#e2e5ea] overflow-y-auto whitespace-pre-wrap flex-1">
              {md}
            </pre>

            <div className="flex items-center justify-end gap-2">
              <button type="button" onClick={copyMarkdown} className="skeuo-btn px-3.5 py-1.5 rounded-md text-xs font-semibold">
                {copied ? "Copied!" : "Copy Markdown"}
              </button>
              <button type="button" onClick={downloadMarkdown} className="skeuo-btn skeuo-btn-primary px-3.5 py-1.5 rounded-md text-xs font-semibold">
                Download .md
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
