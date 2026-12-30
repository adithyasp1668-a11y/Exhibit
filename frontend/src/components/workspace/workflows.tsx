"use client";
import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { RotateCw } from "lucide-react";
import { Problem, SignInFirst, Tag } from "@/components/live/bits";
import { useAction, useLoad, useSignIn } from "@/components/live/provider";
import { formatUtcTimestamp } from "@/lib/format";
import { hasRole } from "@/lib/v2/helpers";
import { v2Api } from "@/lib/v2/client";
import type { V2OutcomeValue } from "@/lib/v2/types";
import {
  byAttention,
  keyOf,
  STATE,
  STEP,
  type WorkflowDetail,
  type WorkflowEvent,
  type WorkflowList,
} from "@/lib/workflows";
import { Blank, Heading, Panel } from "./common";

function Events({ rows }: { rows: (WorkflowEvent & { reason?: string })[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Order</th>
            <th>Step</th>
            <th>Result</th>
            <th>Happened</th>
            <th>Evidence</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.source}/${row.event_id}/${row.received_at}`}>
              <td>{row.sequence}</td>
              <td>{row.operation}</td>
              <td>
                <Tag tone={STEP[row.status][0]}>{STEP[row.status][1]}</Tag>
                {row.reason && <p className="quiet-note">{row.reason}</p>}
              </td>
              <td>
                <time dateTime={row.occurred_at}>
                  {formatUtcTimestamp(row.occurred_at)}
                </time>
              </td>
              {/* Only an identifier from outside, so it is never made a link. */}
              <td>
                <code>{row.evidence_ref}</code>
                <p className="quiet-note">
                  {row.event_id} from {row.source}
                </p>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SettleOutcomeForm({
  detail,
  onDone,
}: {
  detail: WorkflowDetail;
  onDone: () => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const [outcome, setOutcome] = useState<V2OutcomeValue>("completed");
  const [evidenceRef, setEvidenceRef] = useState("");
  const [reason, setReason] = useState("");

  if (detail.state === "complete") return null;
  if (!reviewer) {
    return (
      <SignInFirst>
        Sign in as a reviewer to record the verified transaction outcome.
      </SignInFirst>
    );
  }
  if (!hasRole(reviewer, "reviewer")) {
    return (
      <p className="quiet-note">
        Reviewer role required to record a transaction outcome.
      </p>
    );
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run("settle", async () => {
      await v2Api.settleTransaction(detail.workflow, detail.transaction_id, {
        outcome,
        evidence_ref: evidenceRef.trim(),
        reason: reason.trim(),
        seen_updated_at: detail.updated_at,
      });
      setEvidenceRef("");
      setReason("");
      onDone();
    });
  };

  return (
    <details className="more">
      <summary>
        {detail.outcome ? "Update recorded outcome" : "Record verified outcome"}
      </summary>
      <form className="stack" onSubmit={submit}>
        <p className="quiet-note">
          Record what really happened from an authoritative receipt (for example,
          <code>receipt://orders/123</code>). Exhibit records this note and does
          not independently verify external receipts.
        </p>
        <div className="field-pair">
          <label className="field">
            Outcome
            <select
              value={outcome}
              onChange={(event) => setOutcome(event.target.value as V2OutcomeValue)}
            >
              <option value="completed">Completed</option>
              <option value="refunded">Refunded</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>
          <label className="field">
            Receipt reference (scheme://id)
            <input
              type="text"
              required
              placeholder="receipt://workflow/ref"
              value={evidenceRef}
              onChange={(event) => setEvidenceRef(event.target.value)}
            />
          </label>
        </div>
        <label className="field">
          Reason (5–400 characters)
          <input
            type="text"
            required
            minLength={5}
            maxLength={400}
            placeholder="Confirmed on payment & fulfillment ledger"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <Problem>{error}</Problem>
        <button className="control strong" type="submit" disabled={Boolean(busy)}>
          {busy === "settle" ? "Saving…" : "Record outcome"}
        </button>
      </form>
    </details>
  );
}

function Details({
  workflow,
  transactionId,
  version,
  onChanged,
}: {
  workflow: string;
  transactionId: string;
  version: string;
  onChanged: () => void;
}) {
  // The version changes with every stored event, which reads the history again.
  const { data, error, loading, reload } = useLoad(
    `${workflow}/${transactionId}@${version}`,
    () => v2Api.transaction(workflow, transactionId),
  );
  if (loading)
    return (
      <p className="quiet-note" role="status">
        Loading…
      </p>
    );
  if (!data) return <Problem>{error}</Problem>;
  const [tone, label] = STATE[data.state];
  return (
    <div className="case-body">
      <section className="min-w-0 stack">
        <div className="start">
          <Tag tone={tone}>{label}</Tag>
          {data.environment && <Tag tone="quiet">env: {data.environment}</Tag>}
          {data.settled && data.outcome && (
            <Tag tone="good">Outcome: {data.outcome.outcome}</Tag>
          )}
          {data.incident_id && (
            <Link
              className="text-link"
              href={`/v2-incidents?incident=${encodeURIComponent(data.incident_id)}`}
            >
              Open linked incident →
            </Link>
          )}
        </div>
        <p>{data.reason}</p>
        <p className="quiet-note">
          Follows {data.workflow} version {data.workflow_version}. No transaction
          retry endpoint is available; outcome recording documents what an
          operator verified externally.
        </p>
      </section>
      {data.outcome && (
        <section className="decision">
          <strong>Recorded outcome: {data.outcome.outcome}</strong>
          <span>{data.outcome.reason}</span>
          <small>
            Ref: <code>{data.outcome.evidence_ref}</code> · by{" "}
            {data.outcome.recorded_by} at{" "}
            {formatUtcTimestamp(data.outcome.recorded_at)}
          </small>
        </section>
      )}
      <section className="min-w-0">
        <h2>Steps</h2>
        <ol className="plain-list">
          {data.steps.map((step) => (
            <li key={step.name}>
              {step.name}
              <Tag tone={STEP[step.status][0]}>{STEP[step.status][1]}</Tag>
            </li>
          ))}
        </ol>
      </section>
      {data.retry && (
        <section className="min-w-0">
          <h2>Retry eligibility</h2>
          <Tag tone={data.retry.allowed ? "wait" : "bad"}>
            {data.retry.allowed
              ? "Checks passed (retry execution unavailable)"
              : "Retry blocked"}
          </Tag>
          <ul className="plain-list" style={{ marginTop: 8 }}>
            {data.retry.checks.map((check) => (
              <li key={check.check}>
                <Tag tone={check.ok ? "good" : "bad"}>
                  {check.ok ? "Pass" : "Blocked"}
                </Tag>
                <span>{check.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <SettleOutcomeForm
        detail={data}
        onDone={() => {
          reload();
          onChanged();
        }}
      />
      <section className="min-w-0">
        <h2>Event history</h2>
        <Events rows={data.timeline} />
      </section>
      {data.conflicts.length > 0 && (
        <section className="min-w-0">
          <h2>Refused events</h2>
          <p className="quiet-note">
            These contradict the history above and did not change it.
          </p>
          <Events rows={data.conflicts} />
        </section>
      )}
    </div>
  );
}

export function Workflows() {
  const { reviewer } = useSignIn();
  const list = useLoad<WorkflowList>(reviewer?.name ?? null, () =>
    v2Api.transactions(),
  );
  const { reload, error } = list;
  const [picked, setPicked] = useState("");
  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(reload, 10_000);
    return () => clearInterval(timer);
  }, [reviewer, reload]);

  const data = list.data ?? list.last;
  const items = byAttention(data?.items ?? []);
  const shown = items.find((item) => keyOf(item) === picked) ?? items[0];
  // Stay on this one. Otherwise a new arrival at the top would replace it while it is being read.
  const activeKey = shown ? keyOf(shown) : "";
  return (
    <>
      <Heading
        title="Workflows"
        description="Follow any multi-step transaction, inspect step evidence and retry eligibility, open linked workflow incidents, or record a verified external outcome."
      >
        <Link className="control" href="/v2-incidents">
          Workflow incidents
        </Link>
      </Heading>
      {!reviewer ? (
        <SignInFirst>Sign in to see your workspace’s transactions.</SignInFirst>
      ) : (
        <>
          <Problem>
            {error && data
              ? `${error} You’re seeing the last transactions received.`
              : error}
          </Problem>
          {!data && !error && (
            <p className="quiet-note" role="status">
              Loading…
            </p>
          )}
          {data && (
            <Panel
              title="Transactions"
              action={
                <>
                  <span className="quiet-note">
                    Workspace {data.workspace} ·{" "}
                    {data.total > items.length
                      ? `latest ${items.length} of ${data.total}`
                      : `${data.total} recorded`}
                  </span>
                  <button className="control" onClick={reload}>
                    <RotateCw size={14} /> Refresh
                  </button>
                </>
              }
            >
              {items.length ? (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Transaction</th>
                        <th>Workflow</th>
                        <th>Status</th>
                        <th>Incident</th>
                        <th>Why</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item) => (
                        <tr key={keyOf(item)}>
                          <td>
                            <button
                              className="text-link"
                              aria-pressed={keyOf(item) === activeKey}
                              onClick={() => setPicked(keyOf(item))}
                            >
                              {item.transaction_id}
                            </button>
                          </td>
                          <td>
                            {item.workflow} v{item.workflow_version}
                            {item.environment && (
                              <p className="quiet-note">{item.environment}</p>
                            )}
                          </td>
                          <td>
                            <Tag tone={STATE[item.state][0]}>
                              {STATE[item.state][1]}
                            </Tag>
                            {item.outcome && (
                              <p className="quiet-note">
                                {item.outcome.outcome}
                              </p>
                            )}
                          </td>
                          <td>
                            {item.incident_id ? (
                              <Link
                                className="text-link"
                                href={`/v2-incidents?incident=${encodeURIComponent(item.incident_id)}`}
                              >
                                {item.incident_id.slice(0, 8)}…
                              </Link>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td>{item.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Blank title="No transactions yet">
                  They appear here when a connected system sends its first event.
                </Blank>
              )}
            </Panel>
          )}
          {shown && (
            <Panel title={`${shown.workflow} · ${shown.transaction_id}`}>
              <Details
                workflow={shown.workflow}
                transactionId={shown.transaction_id}
                version={`${shown.updated_at}:${shown.outcome?.recorded_at ?? ""}`}
                onChanged={reload}
              />
            </Panel>
          )}
        </>
      )}
    </>
  );
}
