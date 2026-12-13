"use client";

import { useState } from "react";
import { ReviewIcon } from "@/components/Icons";
import { PanelHeading, StatusBadge } from "@/components/ui";
import { BOUTIQUE_SERVICES, CAUSE_TYPES } from "@/lib/constants";
import { fmtDateTime } from "@/lib/format";

const OPTIONS = [
  { id: "accept", label: "Accept", activeClass: "ex-btn-emerald", verb: "Accept diagnosis" },
  { id: "correct", label: "Correct", activeClass: "ex-btn-amber", verb: "Save correction" },
  { id: "reject", label: "Reject", activeClass: "ex-btn-danger", verb: "Reject diagnosis" },
];

const DECISION_STYLE = {
  accept: "bg-[#064e3b] text-positive",
  correct: "bg-[#78350f] text-warning",
  reject: "bg-[#7f1d1d] text-critical",
};

export default function ReviewBar({ incident, onSubmitReview, submitting }) {
  const top = incident?.causes?.[0];
  const [decision, setDecision] = useState("accept");
  const [reason, setReason] = useState("");
  const [correctedService, setCorrectedService] = useState(top?.service || incident.service);
  const [correctedType, setCorrectedType] = useState(
    CAUSE_TYPES.includes(top?.cause_type) ? top.cause_type : "latency"
  );
  const [correctedSummary, setCorrectedSummary] = useState("");
  const [error, setError] = useState(null);

  const ready = incident.causes?.length > 0 && incident.status !== "investigating";
  const latest = incident.reviews?.[0];
  const current = OPTIONS.find((o) => o.id === decision);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (!reason.trim()) {
      setError("Add a reason. It goes in the audit log with your decision.");
      return;
    }
    if (decision === "correct" && !correctedSummary.trim()) {
      setError("Describe the actual cause so the correction can be scored.");
      return;
    }
    const payload = { decision, reason: reason.trim() };
    if (decision === "correct") {
      payload.corrected_cause = {
        service: correctedService,
        cause_type: correctedType,
        summary: correctedSummary.trim(),
      };
    }
    try {
      await onSubmitReview(payload);
      setReason("");
      setCorrectedSummary("");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-4" aria-labelledby="review-heading">
      <PanelHeading
        icon={<ReviewIcon className="w-4 h-4" />}
        title={<span id="review-heading">Review the diagnosis</span>}
        hint="A diagnosis stays a hypothesis until an engineer accepts, corrects or rejects it."
        right={<StatusBadge status={incident.status} />}
      />

      {ready && (
        <div className="ex-well rounded-lg p-3 [overflow-wrap:anywhere]">
          <p className="font-mono text-xs text-ice">Review target · #1 {top.service}</p>
          <p className="text-sm text-copy mt-1">{top.summary}</p>
        </div>
      )}
      {latest && (
        <div className="ex-panel-flat rounded-lg p-3 text-xs space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`px-1.5 py-0.5 rounded text-label font-mono font-bold uppercase ${DECISION_STYLE[latest.decision]}`}>
              {latest.decision}
            </span>
            <span className="text-muted font-mono text-caption">
              {latest.reviewer}, {fmtDateTime(latest.timestamp)}
            </span>
          </div>
          <p className="text-copy">{latest.reason}</p>
          {latest.corrected_cause && (
            <p className="text-warning font-mono text-caption">
              Actual cause: {latest.corrected_cause.service} ({latest.corrected_cause.cause_type})
              {latest.corrected_cause.summary ? `: ${latest.corrected_cause.summary}` : ""}
            </p>
          )}
        </div>
      )}

      {!ready ? (
        <p className="ex-well rounded-lg p-3 text-xs text-muted">
          {incident.status === "investigating"
            ? "Review opens when the investigation finishes."
            : "There is nothing to review yet. Start the investigation first."}
        </p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3" noValidate>
          <fieldset>
            <legend className="text-caption font-mono text-muted mb-1.5">
              {latest ? "Change your decision" : "Your decision"}
            </legend>
            <div className="flex flex-wrap gap-2" role="radiogroup">
              {OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  role="radio"
                  aria-checked={decision === opt.id}
                  onClick={() => setDecision(opt.id)}
                  className={`ex-btn px-3 py-1.5 rounded-md text-xs font-medium ${
                    decision === opt.id ? opt.activeClass : ""
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </fieldset>

          {decision === "correct" && (
            <div className="ex-panel-flat rounded-lg p-3 grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="corr-service" className="block text-caption font-mono text-muted mb-1">
                  Actual faulty service
                </label>
                <select
                  id="corr-service"
                  value={correctedService}
                  onChange={(e) => setCorrectedService(e.target.value)}
                  className="ex-well w-full px-3 py-1.5 rounded text-xs text-foreground font-mono"
                >
                  {BOUTIQUE_SERVICES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="corr-type" className="block text-caption font-mono text-muted mb-1">
                  Actual cause type
                </label>
                <select
                  id="corr-type"
                  value={correctedType}
                  onChange={(e) => setCorrectedType(e.target.value)}
                  className="ex-well w-full px-3 py-1.5 rounded text-xs text-foreground font-mono"
                >
                  {CAUSE_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="corr-summary" className="block text-caption font-mono text-muted mb-1">
                  What actually happened
                </label>
                <input
                  id="corr-summary"
                  type="text"
                  value={correctedSummary}
                  onChange={(e) => setCorrectedSummary(e.target.value)}
                  placeholder="e.g. redis-cart was evicted, cartservice only failed its probes"
                  className="ex-well w-full px-3 py-1.5 rounded text-xs text-foreground"
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="review-reason" className="block text-caption font-mono text-muted mb-1">
              Reason (saved to the audit log)
            </label>
            <div className="flex flex-col sm:flex-row gap-2.5">
              <input
                id="review-reason"
                type="text"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                aria-invalid={Boolean(error) && !reason.trim()}
                placeholder="e.g. Latency spike in MET-3 matches the slow span in TRACE-2"
                className="ex-well flex-1 px-3 py-2 rounded-md text-xs text-foreground"
              />
              <button
                type="submit"
                disabled={submitting}
                className={`ex-btn ${current.activeClass} px-4 py-2 rounded-md text-xs font-semibold shrink-0`}
              >
                {submitting ? "Saving…" : current.verb}
              </button>
            </div>
          </div>
          {error && (
            <p role="alert" className="text-xs font-mono text-critical">
              {error}
            </p>
          )}
        </form>
      )}

      {incident.reviews?.length > 1 && (
        <details className="pt-2 border-t border-line text-xs">
          <summary className="cursor-pointer text-caption font-mono text-muted py-1">
            Earlier decisions ({incident.reviews.length - 1})
          </summary>
          <ul className="space-y-2 mt-2">
            {incident.reviews.slice(1).map((rev, idx) => (
              <li key={idx} className="ex-well rounded-md p-2.5 flex flex-wrap items-center justify-between gap-2 font-mono">
                <span className="flex items-center gap-2">
                  <span className={`px-1.5 py-0.5 rounded text-label font-bold uppercase ${DECISION_STYLE[rev.decision]}`}>
                    {rev.decision}
                  </span>
                  <span className="text-foreground font-sans">{rev.reason}</span>
                </span>
                <span className="text-caption text-muted">
                  {rev.reviewer}, {fmtDateTime(rev.timestamp)}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
