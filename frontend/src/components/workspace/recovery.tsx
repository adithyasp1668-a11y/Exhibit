"use client";
import { useState } from "react";
import { EmptyTable, Heading, OfflineBadge, Panel } from "./common";

import type { ActionRecord, VerificationState } from "@/types/contracts";
import { actionLabels, verificationLabels } from "@/lib/lifecycle";

const sections = {
  Actions: ["Action", "Target and scope", "Risk", "Expiry", "State"],
  Transactions: [
    "Order",
    "Receipt",
    "Shipping evidence",
    "Exposure",
    "Eligibility",
  ],
  History: ["Decision", "Actor", "Time (UTC)", "Outcome"],
  Lab: ["Environment", "Experiment", "Scope", "Verification"],
};
export function Recovery({
  initial = "Actions",
  action,
  verification,
}: {
  initial?: keyof typeof sections;
  action?: ActionRecord;
  verification?: VerificationState;
}) {
  const [section, setSection] = useState(initial);
  const outcomes = verificationLabels(verification);
  return (
    <>
      <Heading
        title="Recovery"
        description="Review remediation plans, transaction impact, and verified outcomes."
      />
      <Panel title="Recovery workspace" action={<OfflineBadge />}>
        <div className="view-tabs">
          {(Object.keys(sections) as (keyof typeof sections)[]).map((label) => (
            <button
              key={label}
              onClick={() => setSection(label)}
              aria-pressed={section === label}
            >
              {label}
            </button>
          ))}
        </div>
        <EmptyTable
          columns={sections[section]}
          title={
            section === "Lab"
              ? "Restricted lab offline"
              : `${section} unavailable`
          }
          description={
            section === "Lab"
              ? "Experiment controls require a verified lab operator session."
              : "The connected workspace supplies case-scoped records and their current state."
          }
        />
      </Panel>
      {section === "Actions" && (
        <Panel title="Action review">
          <div className="panel-copy">
            <p>
              A versioned plan must identify the exact target, parameters,
              effect, risk and expiry. Execution requires a separately approved
              plan.
            </p>
            <p aria-live="polite">{actionLabels(action).join(" · ")}</p>
            <div className="button-row">
              {["Preview dry run", "Approve", "Block", "Execute"].map((x) => (
                <button key={x} className="control" disabled>
                  {x}
                </button>
              ))}
            </div>
          </div>
        </Panel>
      )}
      <Panel title="Post-recovery verification">
        <dl className="verification-pair">
          <div>
            <dt>Service restoration</dt>
            <dd>{outcomes.service}</dd>
            <p>
              Requires fresh service readings, an operation probe and cleared
              alerts.
            </p>
          </div>
          <div>
            <dt>Customer transaction</dt>
            <dd>{outcomes.transaction}</dd>
            <p>
              Requires independent order reconciliation against the original
              payment receipt.
            </p>
          </div>
        </dl>
      </Panel>
    </>
  );
}
