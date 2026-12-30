"use client";
import { useEffect, useRef } from "react";
import Link from "next/link";
import { ArrowRight, X } from "lucide-react";
import {
  alertTitle,
  causeLabel,
  evidenceIds,
  failedRequests,
  sentence,
  when,
} from "@/lib/live/cases";
import type { Case, Fix } from "@/lib/live/types";
import { Problem, StateTag } from "./bits";
import { STATES as CODE_FIX } from "./code-fix";

const FIX: Record<Fix["status"], string> = {
  none: "No fix was suggested.",
  pending: "Suggested. The safety check hasn’t passed yet.",
  dry_run_ready: "The safety check passed. It hasn’t been run.",
  approved: "Approved and run.",
  blocked: "Blocked by a reviewer.",
};

/** A quick look at one incident without leaving the list. Decisions stay on its page. */
export function CasePreview({
  item,
  onClose,
}: {
  item: Case;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    // Opening it this way keeps focus inside and gives it back on close.
    if (!element?.open) element?.showModal();
    return () => element?.close();
  }, []);
  const lead = item.causes[0];
  const failed = failedRequests(item);
  const evidence = evidenceIds(item).length;
  const fix = item.proposed_action;
  return (
    <dialog
      ref={dialog}
      className="work-dialog"
      data-overlay="preview"
      aria-labelledby="preview-title"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === dialog.current) dialog.current.close();
      }}
    >
      <div className="preview-body">
        <div className="dialog-head">
          <h2 id="preview-title">{alertTitle(item.alert_name)}</h2>
          <button
            className="control"
            aria-label="Close preview"
            onClick={() => dialog.current?.close()}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="case-line">
          <StateTag item={item} />
          <span className="severity" data-level={item.severity}>
            {sentence(item.severity)}
          </span>
          <code>{item.id}</code>
        </div>
        <p>{item.summary}</p>
        <dl className="facts">
          <div>
            <dt>Service</dt>
            <dd>{item.service}</dd>
          </div>
          <div>
            <dt>Opened (UTC)</dt>
            <dd>{when(item.firing_time)}</dd>
          </div>
          <div>
            <dt>Measured</dt>
            <dd>{item.observed_value}</dd>
          </div>
          <div>
            <dt>Failed requests</dt>
            <dd>{failed === null ? "—" : failed.toLocaleString("en-GB")}</dd>
          </div>
        </dl>
        {item.status === "failed" && (
          <Problem>{item.error ?? "The investigation stopped early."}</Problem>
        )}
        <section>
          <h3>
            {item.corrected_cause
              ? "Cause, corrected by a reviewer"
              : item.status === "rejected"
                ? "Rejected cause"
                : item.status === "confirmed"
                  ? "Accepted cause"
                  : item.inconclusive
                    ? "Best guess so far"
                    : "Suspected cause"}
          </h3>
          {item.corrected_cause ? (
            <p>
              <strong>
                {item.corrected_cause.service}:{" "}
                {causeLabel(item.corrected_cause.cause_type).toLowerCase()}
              </strong>
              . {item.corrected_cause.summary}
            </p>
          ) : lead ? (
            <p>
              <strong>
                {lead.service}: {causeLabel(lead.cause_type).toLowerCase()}
              </strong>{" "}
              ({Math.round(lead.confidence * 100)}% sure). {lead.summary}
            </p>
          ) : (
            <p>
              {item.status === "investigating"
                ? "Exhibit is still gathering evidence."
                : item.status === "new"
                  ? "Nobody has looked into this yet."
                  : "No cause was found."}
            </p>
          )}
          {evidence > 0 && (
            <p className="quiet-note">
              {evidence} {evidence === 1 ? "piece" : "pieces"} of evidence
              collected.
            </p>
          )}
        </section>
        {fix && (
          <section>
            <h3>Fix</h3>
            <p>
              {fix.description}{" "}
              {item.code_fix
                ? CODE_FIX[item.code_fix.status].label + "."
                : fix.status === "none" && fix.description
                  ? "This needs a change in the code."
                  : FIX[fix.status]}
            </p>
          </section>
        )}
        <Link className="solid-link" href={`/incidents/${item.id}`}>
          Open incident <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </div>
    </dialog>
  );
}
