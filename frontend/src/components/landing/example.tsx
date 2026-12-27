"use client";

import { type ReactNode, useState } from "react";
import { CHECKOUT_FAILURES, PAYMENT_FAILURES } from "./case-data";
import { ErrorChart } from "./error-chart";
import { NAME_END, NAME_START, RIGHT_LETTERS, RIGHT_NAME, WRONG_LETTERS } from "./typo";

type Finding = {
  id: string;
  proven: boolean;
  text: string;
  title: string;
  evidence: ReactNode;
};

// What the recorded run found, put in everyday words, with the mistake from typo.ts.
// See case-data.ts for the source.
const FINDINGS: Finding[] = [
  {
    id: "change",
    proven: true,
    text: "At 16:44, an update changed where checkout sends payments.",
    title: "Two letters were swapped",
    evidence: (
      <>
        <dl className="lp-digits">
          <div>
            <dt>Before</dt>
            <dd>{RIGHT_NAME}</dd>
          </div>
          <div>
            <dt>After</dt>
            <dd>
              {NAME_START}
              <mark>
                <i aria-hidden="true">{RIGHT_LETTERS}</i>
                <i>{WRONG_LETTERS}</i>
              </mark>
              {NAME_END}
            </dd>
          </div>
        </dl>
        <p>
          No service has that name, so checkout couldn’t reach payments.
        </p>
      </>
    ),
  },
  {
    id: "failures",
    proven: true,
    text: "Thirty seconds later, every checkout was failing.",
    title: "Failed checkouts",
    evidence: (
      <ErrorChart
        values={CHECKOUT_FAILURES}
        what="checkouts"
        label="Failed checkouts. Under 1% until 16:44, then 100% until 16:48."
      />
    ),
  },
  {
    id: "payments",
    proven: true,
    text: "The payment service itself was working.",
    title: "Failed payment requests",
    evidence: (
      <ErrorChart
        values={PAYMENT_FAILURES}
        what="payment requests"
        label="Failed payment requests. Between 0 and 0.2% the whole time."
      />
    ),
  },
  {
    id: "silence",
    proven: false,
    text: "It never reported a problem of its own.",
    title: "No evidence to show",
    evidence: (
      <p>
        Exibit looked for error messages and found none. An empty search isn’t
        something it can show you, so it calls this a guess.
      </p>
    ),
  },
];

export function Example() {
  const [active, setActive] = useState(FINDINGS[0].id);

  return (
    <ul className="lp-findings">
      {FINDINGS.map((finding) => {
        const open = finding.id === active;
        return (
          <li key={finding.id} data-active={open}>
            <button
              type="button"
              aria-expanded={open}
              aria-controls={`evidence-${finding.id}`}
              onClick={() => setActive(finding.id)}
            >
              <span className={finding.proven ? undefined : "lp-guess"}>
                {finding.text}
              </span>
              {!finding.proven && <span className="lp-sr"> (a guess)</span>}
            </button>
            <div
              id={`evidence-${finding.id}`}
              className="lp-evidence"
              hidden={!open}
            >
              <h4>{finding.title}</h4>
              {finding.evidence}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
