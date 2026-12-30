"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useIncidentStream } from "@/hooks/use-incident-stream";
import { exhibitApi } from "@/lib/api";
import {
  approver,
  currentAction,
  orderStage,
  retryRequest,
  secondsLeft,
} from "@/lib/order-recovery";
import {
  causeText,
  evidenceText,
  orderReport,
  words,
} from "@/lib/order-report";
import { traceGraph } from "@/lib/trace-graph";
import type {
  ActionRecord,
  AuditEntry,
  EvidenceRecord,
  Incident,
  ReviewDecision,
} from "@/types/contracts";
import { Problem } from "./bits";
import { CaseMap } from "./case-map";
import { useAction, useLoad, useSignIn } from "./provider";

const clock = (value: string) => new Date(value).toLocaleTimeString();
const FAULTS: Record<string, string> = {
  operation_rejected: "The request was rejected",
  unavailable: "It was unavailable",
  latency: "It was too slow",
  bad_endpoint: "It was called at the wrong address",
};
const SENSITIVITY: Record<string, string> = {
  stable: "same cause",
  changed: "a different cause leads",
  inconclusive: "no clear cause",
};
const SERVICE: Record<string, string> = {
  healthy: "Healthy",
  failed: "Still failing",
  pending: "Not checked yet",
  unknown: "Not checked yet",
};
const CUSTOMER: Record<string, string> = {
  recovered: "Shipped and confirmed",
  manual_review: "Needs a person to look",
  no_impact: "Not affected",
  pending: "Still waiting for the shipment",
};
const NOTICE: Partial<Record<ActionRecord["state"], string>> = {
  blocked: "The last plan was blocked.",
  expired: "The last plan ran out of time. Nothing was sent.",
  invalidated:
    "The evidence or decision changed, so the last plan no longer counts.",
};

interface Step {
  id: number;
  name: string;
  status: string;
}

/**
 * One paid order that was refused before shipping: find out why, decide, preview,
 * approve, run, check. Approving and running are separate on purpose.
 */
export function OrderRecovery({
  incident,
  transaction,
  onChange,
}: {
  incident: string;
  transaction: string;
  onChange: () => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const [steps, setSteps] = useState<Step[]>([]);
  const [found, setFound] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [again, setAgain] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  const {
    data,
    error: failed,
    reload,
  } = useLoad(incident, async () => {
    const [item, order, list] = await Promise.all([
      exhibitApi.getIncident(incident),
      exhibitApi.getTransaction(transaction),
      exhibitApi.listActions({ incident_id: incident }),
    ]);
    const action = currentAction(list.items);
    const audit = action
      ? (await exhibitApi.getActionAudit(action.action_id)).items
      : [];
    return { item, order, action, audit };
  });


  // Earlier events arrive in a burst when the page opens. One read covers them all.
  const waiting = useRef<ReturnType<typeof setTimeout>>(undefined);
  const refresh = useCallback(() => {
    clearTimeout(waiting.current);
    waiting.current = setTimeout(() => {
      reload();
      onChange();
    }, 250);
  }, [reload, onChange]);
  useEffect(() => () => clearTimeout(waiting.current), []);

  const { status: live } = useIncidentStream({
    incidentId: incident,
    onGapOrReset: refresh,
    onEvent: ({ id, event, payload }) => {
      if (event === "job.started") {
        setSteps([]);
        setFound([]);
      }
      if (event === "evidence.added")
        return setFound((ids) => [...ids, String(payload.evidence_id)]);
      if (event === "tool.finished")
        return setSteps((list) => {
          const name = String(payload.step);
          const step = { id, name, status: String(payload.status) };
          return list.some((other) => other.name === name)
            ? list.map((other) => (other.name === name ? step : other))
            : [...list, step];
        });
      refresh();
    },
  });

  const records = useRef(new Map<string, EvidenceRecord>());
  const evidence = useLoad(found.length ? found.join() : null, () =>
    Promise.all(
      found.map(async (id) => {
        const known =
          records.current.get(id) ?? (await exhibitApi.getEvidence(id));
        records.current.set(id, known);
        return known;
      }),
    ),
  );

  const traced = data?.item.finding ? data.item.trace_ids[0] : undefined;
  // The backend keeps a trace only if the lab returned one, so none is normal.
  const trace = useLoad(traced ? `${data?.item.job_id}:${traced}` : null, () =>
    exhibitApi.getTrace(traced!),
  );
  const edges = trace.data
    ? traceGraph(trace.data).edges.map((edge) => ({
        caller: edge.source,
        callee: edge.target,
      }))
    : [];

  const open =
    data?.action?.state === "pending" || data?.action?.state === "approved";
  const expires = open ? data?.action?.expires_at : undefined;
  // The backend tries a new refusal once by itself, while its evidence is fresh.
  const untried =
    data?.item.status === "open" && data.item.evidence_version === 1;
  useEffect(() => {
    if (!expires && !untried) return;
    const timer = setInterval(() => {
      setNow(Date.now());
      // Ask until the backend agrees that the plan has run out.
      if (expires && Date.now() >= Date.parse(expires)) refresh();
    }, 1000);
    return () => clearInterval(timer);
  }, [expires, untried, refresh]);

  if (!data)
    return failed ? (
      <>
        <Problem>{failed}</Problem>
        <button className="control" onClick={reload}>
          Try again
        </button>
      </>
    ) : (
      <p className="quiet-note" role="status">
        Loading this order’s case…
      </p>
    );

  const { item, order, action, audit } = data;
  const stage = orderStage(item, order, action, now);
  const act = (name: string, work: () => Promise<unknown>) =>
    void run(name, async () => {
      try {
        await work();
        setReason("");
        setAgain(false);
      } finally {
        // Even a refused step can leave a record, so always read the result.
        reload();
        onChange();
      }
    });
  const plan = { plan_version: action?.plan_version ?? 1 };
  const owner = approver(audit);
  const mine = !owner || owner === reviewer?.name;
  const left = action ? secondsLeft(action, now) : 0;
  // An unused plan that ran out reads as expired, whatever it was when last fetched.
  const lapsed = action?.state === "pending" || action?.state === "approved";
  const notice = action && NOTICE[lapsed ? "expired" : action.state];
  const review = item.review;
  const canReview = stage === "review" || again;
  const canDecide = reviewer?.roles.includes("reviewer");
  const canDispatch = reviewer?.roles.includes("operator");

  return (
    <section className="stack" aria-label="Order recovery">
      <dl className="facts">
        <div>
          <dt>Shipping service</dt>
          <dd>{SERVICE[item.verification.service_state]}</dd>
        </div>
        <div>
          <dt>This customer’s order</dt>
          <dd>{CUSTOMER[item.verification.transaction_state]}</dd>
        </div>
        <div>
          <dt>Updates</dt>
          <dd role="status">
            {live === "live"
              ? "Live"
              : live === "stale"
                ? "Reconnecting…"
                : "Connecting…"}
          </dd>
        </div>
      </dl>

      {stage === "investigate" && (
        <>
          <p>
            {untried && now - Date.parse(item.opened_at) < 90_000
              ? "The investigation starts by itself in about 30 seconds, once the evidence has arrived."
              : "The investigation didn’t run by itself. Start it to find out why shipping was refused."}
          </p>
          <button
            className="control strong"
            disabled={Boolean(busy) || !canDispatch}
            onClick={() =>
              act("investigate", () =>
                exhibitApi.startInvestigation(incident, item.evidence_version),
              )
            }
          >
            {busy ? "Starting…" : "Start investigation"}
          </button>
        </>
      )}

      {steps.length > 0 && (
        <details className="more" open={stage === "watching"}>
          <summary>Checks ({steps.length})</summary>
          <ul className="plain-list">
            {steps.map((step) => (
              <li key={step.name}>
                {words(step.name)} · {words(step.status)}
              </li>
            ))}
          </ul>
        </details>
      )}
      {stage === "watching" && <p role="status">Investigating…</p>}

      {orderReport(item, order, evidence.data ?? [], stage).map((part) => (
        <div key={part.title}>
          <h3>{part.title}</h3>
          <ul className="plain-list">
            {part.lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      ))}
      <Checks item={item} evidence={evidence.data ?? []} />
      <Problem>{evidence.error}</Problem>
      {edges.length > 0 && <CaseMap edges={edges} />}

      {review && (
        <p>
          <strong>
            {review.decision === "confirm"
              ? "Cause confirmed"
              : review.decision === "correct"
                ? "Cause corrected"
                : "Cause rejected"}
          </strong>{" "}
          by {review.actor_id}: {review.reason}
          {review.correction &&
            ` (${review.correction.service}, ${words(review.correction.fault_type)})`}
        </p>
      )}
      {canReview && !canDecide ? (
        <p>Only a reviewer can record this decision.</p>
      ) : canReview ? (
        <Decide
          key={item.job_id}
          item={item}
          evidence={evidence.data ?? []}
          onSaved={() => {
            setAgain(false);
            reload();
          }}
        />
      ) : (
        canDecide && ["rejected", "preview", "decide", "run"].includes(stage) && (
          <button className="control" onClick={() => setAgain(true)}>
            Change this decision
          </button>
        )
      )}

      {stage === "rejected" && (
        <p>The cause was rejected, so nothing can be sent for this order.</p>
      )}
      {stage === "blocked" && (
        <p>
          This order can’t be retried: {words(order.eligibility_reason)}. Check
          it by hand.
        </p>
      )}

      {!canDispatch && ["investigate", "preview", "decide", "run", "check"].includes(stage) && (
        <p>An operator is required for this step.</p>
      )}
      {stage === "preview" && !again && (
        <>
          {notice && <p className="quiet-note">{notice}</p>}
          <p>
            Preview one shipping retry. This checks the order and the shipping
            service, and sends nothing.
          </p>
          <button
            className="control strong"
            disabled={Boolean(busy) || !canDispatch}
            onClick={() =>
              act("preview", () => {
                const wanted = retryRequest(item, order);
                if (!wanted)
                  throw new Error(
                    "This order’s receipt or rejection is missing.",
                  );
                return exhibitApi.dryRunAction(wanted);
              })
            }
          >
            {busy === "preview" ? "Checking…" : "Preview shipping retry"}
          </button>
        </>
      )}

      {action && (stage === "decide" || stage === "run") && !again && (
        <div className="stack">
          <strong>
            {stage === "decide"
              ? "Approve this retry?"
              : "Approved. Nothing has been sent yet."}
          </strong>
          <p>
            {action.effect}. Checked: {action.preconditions.join(", ")}.
          </p>
          <p className="quiet-note" role="timer">
            {left} seconds left to{" "}
            {stage === "decide" ? "approve and run" : "run"} it.
          </p>
          {stage === "run" && !mine && (
            <p>Only {owner}, who approved it, can run it.</p>
          )}
          <label className="field">
            {stage === "decide"
              ? "Why (at least 5 characters)"
              : "Why, if you block it"}
            <input
              maxLength={400}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <div className="button-row">
            {stage === "decide" ? (
              <button
                className="control strong"
                disabled={Boolean(busy) || !canDispatch || reason.trim().length < 5}
                onClick={() =>
                  act("approve", () =>
                    exhibitApi.approveAction(action.action_id, {
                      ...plan,
                      reason: reason.trim(),
                    }),
                  )
                }
              >
                {busy === "approve" ? "Approving…" : "Approve"}
              </button>
            ) : (
              <button
                className="control strong"
                disabled={Boolean(busy) || !mine || !canDispatch}
                onClick={() =>
                  act("run", () =>
                    exhibitApi.executeAction(action.action_id, plan),
                  )
                }
              >
                {busy === "run" ? "Sending…" : "Send the shipment"}
              </button>
            )}
            <button
              className="control"
              disabled={Boolean(busy) || !canDispatch || reason.trim().length < 5}
              onClick={() =>
                act("block", () =>
                  exhibitApi.blockAction(action.action_id, {
                    ...plan,
                    reason: reason.trim(),
                  }),
                )
              }
            >
              Block
            </button>
          </div>
        </div>
      )}

      {action && stage === "check" && (
        <>
          <p>
            {action.state === "unknown"
              ? "The lab didn’t confirm the result. Check it before doing anything else. It won’t be sent again."
              : "Sent. Waiting for the shipment to be confirmed."}
          </p>
          <button
            className="control"
            disabled={Boolean(busy) || !canDispatch}
            onClick={() =>
              act("check", () => exhibitApi.verifyAction(action.action_id))
            }
          >
            {busy === "check" ? "Checking…" : "Check the result"}
          </button>
        </>
      )}
      {stage === "done" && (
        <p>
          <strong>Recovery action verified.</strong>{" "}
          {item.verification.service_state !== "healthy" && "Service recovery is still unconfirmed."}
        </p>
      )}
      <Problem>{error}</Problem>
      {audit.length > 0 && <History audit={audit} />}
    </section>
  );
}

function Checks({
  item,
  evidence,
}: {
  item: Incident;
  evidence: EvidenceRecord[];
}) {
  const finding = item.finding;
  if (!finding) return null;
  return (
    <details className="more">
      <summary>How the cause was checked</summary>
      <ul className="plain-list">
        {finding.hypotheses.map((cause) => (
          <li key={cause.hypothesis_id}>
            {cause.hypothesis_id === finding.lead_id && (
              <strong>Most likely: </strong>
            )}
            {causeText(cause.service, cause.fault_type)}.{" "}
            {cause.supporting_ids.length} for, {cause.contradicting_ids.length}{" "}
            against
          </li>
        ))}
        {evidence.map((row) => (
          <li key={row.evidence_id}>
            {finding.critical_ids.includes(row.evidence_id) && "Key · "}
            {row.source}: {evidenceText(row)}
          </li>
        ))}
        {finding.sensitivity
          .filter((test) => test.omitted_source)
          .map((test, index) => (
            <li key={index}>
              Without {test.omitted_source}: {SENSITIVITY[test.outcome]}
            </li>
          ))}
      </ul>
      {!finding.lead_id && <p className="quiet-note">{finding.summary}</p>}
    </details>
  );
}

/** Confirm, correct or reject. This never sends anything by itself. */
function Decide({
  item,
  evidence,
  onSaved,
}: {
  item: Incident;
  evidence: EvidenceRecord[];
  onSaved: () => void;
}) {
  const { busy, error, run, setError } = useAction();
  const lead = item.finding?.hypotheses.find(
    (cause) => cause.hypothesis_id === item.finding?.lead_id,
  );
  const usable = evidence.filter(
    (row) =>
      row.status === "ok" && row.evidence_version === item.evidence_version,
  );
  const [chosen, setChosen] = useState<ReviewDecision | null>(null);
  const [reason, setReason] = useState("");
  const [service, setService] = useState("shippingservice");
  const [fault, setFault] = useState("operation_rejected");
  const [picked, setPicked] = useState<string[]>([]);
  const choices: [ReviewDecision, string, boolean][] = [
    ["confirm", "Confirm", Boolean(lead)],
    ["correct", "Correct", usable.length > 0],
    ["reject", "Reject", true],
  ];
  const services = [
    ...new Set([
      "shippingservice",
      item.service,
      ...evidence.map((row) => row.service),
    ]),
  ];
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        if (!chosen) return setError("Choose confirm, correct or reject.");
        if (!reason.trim()) return setError("Say what supports your decision.");
        if (chosen === "correct" && !picked.length)
          return setError("Pick the evidence that shows the real cause.");
        void run("review", async () => {
          await exhibitApi.submitReview(item.incident_id, {
            evidence_version: item.evidence_version,
            decision: chosen,
            reason: reason.trim(),
            correction:
              chosen === "correct"
                ? { service, fault_type: fault, evidence_ids: picked }
                : null,
          });
          onSaved();
        });
      }}
    >
      <h3>Is this the right cause?</h3>
      <div className="choice" role="group" aria-label="Your decision">
        {choices.map(([value, text, allowed]) => (
          <button
            type="button"
            key={value}
            disabled={!allowed}
            aria-pressed={chosen === value}
            onClick={() => {
              setChosen(value);
              setError("");
            }}
          >
            {text}
          </button>
        ))}
      </div>
      {!lead && (
        <p className="quiet-note">
          {usable.length
            ? "There is no leading cause to confirm. If the evidence shows one, correct it."
            : "There is no leading cause and no usable evidence, so this can only be rejected."}
        </p>
      )}
      {chosen === "correct" && (
        <>
          <div className="field-pair">
            <label className="field">
              Service that failed
              <select
                value={service}
                onChange={(event) => setService(event.target.value)}
              >
                {services.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              What went wrong
              <select
                value={fault}
                onChange={(event) => setFault(event.target.value)}
              >
                {Object.entries(FAULTS).map(([value, text]) => (
                  <option key={value} value={value}>
                    {text}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <fieldset className="evidence-picks">
            <legend>Evidence that shows it</legend>
            {usable.map((row) => (
              <label key={row.evidence_id}>
                <input
                  type="checkbox"
                  checked={picked.includes(row.evidence_id)}
                  onChange={(event) =>
                    setPicked((ids) =>
                      event.target.checked
                        ? [...ids, row.evidence_id]
                        : ids.filter((id) => id !== row.evidence_id),
                    )
                  }
                />
                {evidenceText(row)}
              </label>
            ))}
          </fieldset>
        </>
      )}
      <label className="field">
        What supports your decision?
        <textarea
          rows={2}
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </label>
      <Problem>{error}</Problem>
      <button className="control strong" disabled={Boolean(busy)}>
        {busy ? "Saving…" : "Save decision"}
      </button>
    </form>
  );
}

function History({ audit }: { audit: AuditEntry[] }) {
  return (
    <details className="more">
      <summary>Who did what ({audit.length})</summary>
      <ul className="plain-list">
        {audit.map((entry, index) => (
          <li key={index}>
            {clock(entry.occurred_at)} · {entry.actor_id} · {words(entry.state)}
            {entry.reason && `: ${entry.reason}`}
          </li>
        ))}
      </ul>
    </details>
  );
}
