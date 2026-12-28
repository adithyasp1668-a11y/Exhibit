"use client";
import { useEffect, useState } from "react";
import { RotateCw } from "lucide-react";
import { Problem, SignInFirst, Tag } from "@/components/live/bits";
import { useLoad, useSignIn } from "@/components/live/provider";
import { request } from "@/lib/live/client";
import { formatUtcTimestamp } from "@/lib/format";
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

const BASE = "/api/v2/transactions";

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

function Details({ path, version }: { path: string; version: string }) {
  // The version changes with every stored event, which reads the history again.
  const { data, error, loading } = useLoad(`${path}@${version}`, () =>
    request<WorkflowDetail>(`${BASE}/${path}`),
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
      <section className="min-w-0">
        <Tag tone={tone}>{label}</Tag>
        <p>{data.reason}</p>
        <p className="quiet-note">
          Follows {data.workflow} version {data.workflow_version}. Exhibit only
          records this transaction and can’t retry any of its steps.
        </p>
      </section>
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
  const list = useLoad(reviewer?.name ?? null, () =>
    request<WorkflowList>(BASE),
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
  if (shown && keyOf(shown) !== picked) setPicked(keyOf(shown));
  return (
    <>
      <Heading
        title="Workflows"
        description="Follow any multi-step transaction and see which step stopped it. This preview only shows records. It can’t change or retry anything."
      />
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
                        <th>Why</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item) => (
                        <tr key={keyOf(item)}>
                          <td>
                            <button
                              className="text-link"
                              aria-pressed={item === shown}
                              onClick={() => setPicked(keyOf(item))}
                            >
                              {item.transaction_id}
                            </button>
                          </td>
                          <td>
                            {item.workflow} v{item.workflow_version}
                          </td>
                          <td>
                            <Tag tone={STATE[item.state][0]}>
                              {STATE[item.state][1]}
                            </Tag>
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
              <Details path={keyOf(shown)} version={shown.updated_at} />
            </Panel>
          )}
        </>
      )}
    </>
  );
}
