"use client";

import { Button, Feedback, Overlay } from "@/components/Controls";

import { useState } from "react";
import { getAuditSummary, getExhibit } from "@/api";
import { CloseIcon } from "@/components/Icons";

/** What the postmortem may call the root cause: the reviewer's verdict comes before Gemini's ranking. */
function rootCause(incident) {
  const top = incident?.causes?.[0];
  if (!top) return "_Pending diagnosis._";
  const ranked = `${top.service} (${top.cause_type}), ${Math.round(top.confidence * 100)}% confidence`;
  const actual = incident.corrected_cause;
  if (actual)
    return `**${actual.service} (${actual.cause_type}), corrected by the reviewer**\n\n${actual.summary}\n\nExhibit's original diagnosis was ${ranked}: ${top.summary}`;
  if (incident.status === "rejected") return `_Not established._ The reviewer rejected Exhibit's diagnosis of ${ranked}: ${top.summary}`;
  const standing = incident.status === "confirmed" ? "confirmed by the reviewer" : "a hypothesis until a reviewer confirms it";
  return `**${ranked}**, ${standing}\n\n${top.summary}`;
}

function buildPostmortemMarkdown(incident) {
  const top = incident?.causes?.[0];
  const overruled = incident.corrected_cause || incident.status === "rejected";
  const lines = [
    `# Postmortem: ${incident.alert_name} (${incident.id})`,
    "",
    `- **Status:** ${incident.status}`,
    `- **Alerting Service:** \`${incident.service}\``,
    `- **Metric / Threshold:** \`${incident.metric}\` (${incident.threshold})`,
    `- **Fired At:** ${incident.firing_time}`,
    incident.runbook_used ? `- **Runbook Applied:** ${incident.runbook_used}` : null,
    "",
    `- **Telemetry:** ${incident.data_source || "unspecified"}`,
    "## Root Cause",
    rootCause(incident),
    "",
    overruled ? "## Evidence & Claims (for Exhibit's original diagnosis)" : "## Evidence & Claims",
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
    incident.proposed_action?.recovery
      ? `- Simulator observation at ${incident.proposed_action.recovery.checked_at} · ${incident.proposed_action.recovery.service} · ${incident.proposed_action.recovery.metric} · ${incident.proposed_action.recovery.values.join(" → ")} ${incident.proposed_action.recovery.unit} · limit ${incident.proposed_action.recovery.limit}${incident.proposed_action.recovery.unit}. Alert clearance unverified.`
      : incident.proposed_action?.status === "approved" ? "- Recovery unverified. Check fresh telemetry." : null,
    ...(incident.action_log || []).map(entry => `- ${entry.timestamp} · ${entry.event} by ${entry.actor}`),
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
  const [copyStatus, setCopyStatus] = useState("");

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
      const audit = await getAuditSummary(incident.id).catch(() => null);
      const caseFile = { exported_at: new Date().toISOString(), ...incident, exhibits,
        audit_summary: audit, audit_available: audit !== null,
        recovery_verified: incident.proposed_action?.status === "approved" ? null : undefined };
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
      setCopyStatus("Markdown copied.");
    } catch {
      setCopyStatus("Clipboard unavailable. Select the report text to copy it.");
    }
  };

  const disabled = !incident.causes?.length;

  return (
    <>
      <span className="inline-flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-haspopup="dialog" onClick={() => { setCopyStatus(""); setShowPostmortem(true); }}
          disabled={disabled}
          className="ex-btn px-3 py-1.5 rounded-md text-xs font-semibold"
          title={disabled ? "Available once there is a diagnosis" : "Preview and export Markdown postmortem"}
        >
          Postmortem (.md)
        </button>
        <button
          type="button"
          onClick={downloadJson}
          disabled={busy || disabled}
          className="ex-btn px-3 py-1.5 rounded-md text-xs font-semibold"
          title={disabled ? "Available once there is a diagnosis" : undefined}
        >
          {busy ? "Preparing…" : "Case JSON"}
        </button>
        {error && <span className="text-caption font-mono text-critical">{error}</span>}
      </span>

      {showPostmortem && (
        <Overlay label="Postmortem report" onDismiss={() => setShowPostmortem(false)}>
          <div className="ex-panel rounded-2xl w-full max-w-2xl max-h-[85vh] flex flex-col p-5 space-y-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-foreground">
                  Executive Postmortem Report ({incident.id})
                </h2>
                <p className="text-caption text-muted">
                  Evidence-backed Markdown summary ready for Slack, Notion, or GitHub.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowPostmortem(false)}
                className="ex-btn p-1.5 rounded-md"
                aria-label="Close postmortem modal"
              >
                <CloseIcon className="w-4 h-4" />
              </button>
            </div>

            <pre className="ex-well rounded-xl p-4 text-xs font-mono text-copy overflow-y-auto whitespace-pre-wrap flex-1">
              {md}
            </pre>

            <Feedback>{copyStatus}</Feedback>
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button onClick={copyMarkdown}>Copy Markdown</Button>
              <Button tone="primary" onClick={downloadMarkdown}>Download .md</Button>
            </div>
          </div>
        </Overlay>
      )}
    </>
  );
}
