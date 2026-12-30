"use client";
import { useState } from "react";
import Link from "next/link";
import {
  CaseTable,
  LinkBadge,
  Problem,
  SignInFirst,
  Tag,
  Waiting,
} from "@/components/live/bits";
import { CodeFixPanel, hasCode } from "@/components/live/code-fix";
import { FixPanel, SettleForm } from "@/components/live/fix-panel";
import { Lab } from "@/components/live/lab";
import { Purchases } from "@/components/live/purchases";
import { useLive, useLoad, useSignIn } from "@/components/live/provider";
import { alertTitle, caseState, when, type Tone } from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import type { OpenStep, RunStep } from "@/lib/live/types";
import { Blank, Heading, Panel } from "./common";

const KIND: Record<RunStep["kind"], string> = {
  simulation: "Trial on a copy",
  comparison: "Fixes compared",
  dry_run: "Safety check",
  execute: "Fix run",
  recovery_check: "Recovery check",
};
const RESULT: Record<RunStep["status"], [Tone, string]> = {
  running: ["busy", "Running"],
  succeeded: ["good", "Finished"],
  failed: ["bad", "Failed"],
  interrupted: ["act", "Result not known"],
};
const TABS = ["Customer orders", "Fixes", "Needs a check", "Every step", "Practice"] as const;
type Tab = (typeof TABS)[number];

function Fixes() {
  const { cases } = useLive();
  const [chosen, setChosen] = useState("");
  const withFix = cases?.filter((item) => item.proposed_action || item.code_fix || hasCode(item)) ?? [];
  // Whatever still needs someone comes first.
  const sorted = [
    ...withFix.filter((item) => caseState(item).open),
    ...withFix.filter((item) => !caseState(item).open),
  ];
  const item = sorted.find((other) => other.id === chosen) ?? sorted[0];
  if (!item)
    return (
      <Waiting title="No fixes yet">
        When an investigation suggests a fix, it waits here for a person.
      </Waiting>
    );
  return (
    <>
      <CaseTable
        cases={sorted}
        columns={["case", "state", "service"]}
        extra={[
          {
            head: "",
            cell: (row) => (
              <button
                className="control"
                aria-pressed={row.id === item.id}
                onClick={() => setChosen(row.id)}
              >
                {row.id === item.id ? "Shown below" : "Show fix"}
              </button>
            ),
          },
        ]}
      />
      <div className="fix-detail">
        <h3>
          <Link href={`/incidents/${item.id}`}>
            {alertTitle(item.alert_name)}
          </Link>
        </h3>
        <FixPanel key={`${item.id}${item.proposed_action?.id}`} item={item} />
        <CodeFixPanel key={`code${item.id}`} item={item} />
      </div>
    </>
  );
}

function CheckItem({ open }: { open: OpenStep }) {
  const { reviewer } = useSignIn();
  const { cases } = useLive();
  const step = open.transaction;
  const item = cases?.find((other) => other.id === step.incident_id);
  return (
    <article className="check-item">
      <h3>
        <Link href={`/incidents/${step.incident_id}`}>
          {item ? alertTitle(item.alert_name) : step.incident_id}
        </Link>
      </h3>
      <p>
        {KIND[step.kind]} by {step.actor}, {when(step.started_at)} UTC
      </p>
      {step.command && <pre className="command">{step.command}</pre>}
      <p>{open.next_step}</p>
      {reviewer ? (
        <SettleForm open={open} />
      ) : (
        <SignInFirst>
          Sign in as a reviewer to record what you find.
        </SignInFirst>
      )}
    </article>
  );
}

function Steps() {
  // Listed again whenever a case changes, since every step belongs to one.
  const { cases } = useLive();
  const key = (cases ?? [])
    .map(
      (item) =>
        `${item.id}${item.proposed_action?.status}${item.action_log.length}${item.proposed_action?.recovery?.checked_at}${item.proposed_action?.simulation?.simulated_at}${item.fix_comparison?.compared_at}`,
    )
    .join();
  const { data, error } = useLoad(cases ? key : null, api.steps);
  if (error) return <Problem>{error}</Problem>;
  if (!data)
    return <Waiting title="Loading">Loading the list of steps.</Waiting>;
  if (!data.length)
    return (
      <Blank title="Nothing has been run">
        Trials, safety checks, fixes and recovery checks are listed here.
      </Blank>
    );
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Step</th>
            <th>Result</th>
            <th>Incident</th>
            <th>By</th>
            <th>Started (UTC)</th>
          </tr>
        </thead>
        <tbody>
          {data.map((step) => (
            <tr key={step.id}>
              <td>
                <details className="more">
                  <summary>{KIND[step.kind]}</summary>
                  {step.command && <pre>{step.command}</pre>}
                  {step.detail && <p>{step.detail}</p>}
                </details>
              </td>
              <td>
                <Tag tone={RESULT[step.status][0]}>
                  {RESULT[step.status][1]}
                </Tag>
              </td>
              <td>
                <Link
                  className="text-link"
                  href={`/incidents/${step.incident_id}`}
                >
                  {step.incident_id}
                </Link>
              </td>
              <td>{step.actor}</td>
              <td>{when(step.started_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Recovery({ initial = "Fixes" }: { initial?: Tab }) {
  const [tab, setTab] = useState<Tab>(initial);
  const { openSteps, cases } = useLive();
  return (
    <>
      <Heading
        title="Fixes"
        description="Test a proposed change on a copy first. For a suggested fix, approving also runs it. A shipment is approved and sent separately. Check the result afterward."
      />
      <Panel title="Fixes and checks" action={<LinkBadge />}>
        <div className="view-tabs">
          {TABS.map((label) => (
            <button
              key={label}
              onClick={() => setTab(label)}
              aria-pressed={tab === label}
            >
              {label}
              {label === "Needs a check" && openSteps.length > 0 && (
                <span className="count">{openSteps.length}</span>
              )}
            </button>
          ))}
        </div>
        {tab === "Customer orders" && <Purchases />}
        {tab === "Fixes" && <Fixes />}
        {tab === "Needs a check" &&
          (openSteps.length ? (
            openSteps.map((open) => (
              <CheckItem key={open.transaction.id} open={open} />
            ))
          ) : cases ? (
            <Blank title="Nothing to check">
              Every fix that ran has a clear result.
            </Blank>
          ) : (
            <Waiting title="Loading">Loading open checks.</Waiting>
          ))}
        {tab === "Every step" && <Steps />}
        {tab === "Practice" && (
          <div className="case-body">
            <Lab />
          </div>
        )}
      </Panel>
    </>
  );
}
