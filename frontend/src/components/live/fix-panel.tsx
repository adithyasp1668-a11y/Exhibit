"use client";
import { useState } from "react";
import { api } from "@/lib/live/client";
import {
  approvalLock,
  canCheckRecovery,
  improving,
  reading as show,
  recovered,
  when,
} from "@/lib/live/cases";
import type { Case, Fix, OpenStep, Settlement } from "@/lib/live/types";
import { Problem, SignInFirst, Tag } from "./bits";
import { FixOptions } from "./fix-options";
import { useAction, useLive, useSignIn } from "./provider";

const VERDICT = {
  recovers: { tone: "good", label: "Should fix it" },
  does_not_recover: { tone: "bad", label: "Didn’t fix it" },
  not_needed: { tone: "quiet", label: "Not needed" },
  makes_worse: { tone: "bad", label: "Made it worse" },
} as const;
const METRIC: Record<string, string> = {
  error_rate: "Failed requests",
  p95_latency: "Slowest responses",
  restarts: "Restarts",
};
const LOG = {
  dry_run: "Safety check",
  approved: "Approved and run",
  blocked: "Blocked",
  failed: "Failed",
};

/** For a step that ended without a clear answer: a person says what they found. */
export function SettleForm({ open }: { open: OpenStep }) {
  const { put, refresh } = useLive();
  const { busy, error, run, setError } = useAction();
  const [note, setNote] = useState("");
  const answers: [Settlement, string][] =
    open.reason === "outcome_unknown"
      ? [
          ["ran", "It ran"],
          ["did_not_run", "It didn’t run"],
        ]
      : [
          ["recovered", "It’s working again"],
          ["not_recovered", "Still failing"],
        ];
  if (open.reason === "stuck") return null;
  const save = (result: Settlement) => {
    if (!note.trim()) return setError("Say how you know.");
    void run(result, async () => {
      put(await api.settle(open.transaction.id, result, note.trim()));
      setNote("");
      await refresh();
    });
  };
  return (
    <div className="stack">
      <label className="field">
        What did you find, and how do you know?
        <textarea
          rows={2}
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
      <Problem>{error}</Problem>
      <div className="button-row">
        {answers.map(([result, label]) => (
          <button
            key={result}
            className="control"
            disabled={Boolean(busy)}
            onClick={() => save(result)}
          >
            {busy === result ? "Saving…" : label}
          </button>
        ))}
      </div>
    </div>
  );
}

function AfterRun({ item, fix }: { item: Case; fix: Fix }) {
  const { openSteps } = useLive();
  const works = recovered(fix);
  const better = improving(fix);
  const open = openSteps.find((step) => step.transaction.incident_id === item.id);
  const check = fix.recovery;
  return (
    <>
      <p>
        Run by {fix.approved_by} on {when(fix.executed_at)} UTC.
        {fix.approval_reason ? ` Reason: ${fix.approval_reason}` : ""}
      </p>
      <Tag
        tone={works ? "good" : works === false && !better ? "bad" : "act"}
      >
        {works
          ? "Working again"
          : better
            ? "Getting better"
            : works === false
              ? "Still failing"
              : "Not checked yet"}
      </Tag>
      {check && (
        <p>
          {METRIC[check.metric] ?? check.metric} on {check.service}:{" "}
          {check.values.map((value) => show(value, check.unit)).join(", then ")}.
          Healthy is below {check.limit}
          {check.unit}. Checked {when(check.checked_at)} UTC.
        </p>
      )}
      {fix.recovery_confirmation && (
        <p>
          {fix.recovery_confirmation.confirmed_by}:{" "}
          {fix.recovery_confirmation.note}
        </p>
      )}
      {better ? (
        <p>The numbers are falling. Check again in half a minute.</p>
      ) : (
        open && <p>{open.next_step}</p>
      )}
    </>
  );
}

/** From a suggested command to a checked repair. A person approves it here; autopilot.tsx shows the ones Exhibit runs by itself. */
export function FixPanel({ item }: { item: Case }) {
  const { reload, refresh, openSteps } = useLive();
  const { reviewer } = useSignIn();
  const { busy, error, run, setError } = useAction();
  const [asking, setAsking] = useState<"approve" | "block" | null>(null);
  const [reason, setReason] = useState("");
  const fix = item.proposed_action;
  if (!fix)
    return (
      <div className="stack">
        {item.initial_suggestion ? <>
          <strong>Initial suggestion for review</strong>
          <p>{item.initial_suggestion}</p>
          <small>Verify the cause before acting on this suggestion.</small>
        </> : <p className="quiet-note">
          {item.status === "new" || item.status === "investigating"
            ? "A fix may be suggested once the cause is known."
            : "No safe fix was suggested. This one needs a person."}
        </p>}
        <FixOptions item={item} />
      </div>
    );

  const trial = fix.simulation;
  const open = openSteps.find((step) => step.transaction.incident_id === item.id);
  const lock =
    open?.reason === "outcome_unknown"
      ? "Nobody knows yet whether the last command ran. Record what you find first."
      : approvalLock(item, reviewer?.name ?? "");
  const waiting = fix.status === "pending" || fix.status === "dry_run_ready";
  const live = waiting && Boolean(fix.command);
  const overruled = item.status === "rejected" || Boolean(item.corrected_cause);
  const needsReview = item.review_before_dry_run && item.status === "diagnosed";
  const failedTrial =
    trial?.verdict === "does_not_recover" || trial?.verdict === "makes_worse";
  const simulated = item.data_source === "simulated";

  // A failed step is saved on the case too, so load it again either way.
  const act = async (name: string, work: () => Promise<unknown>) => {
    const done = await run(name, async () => {
      try {
        await work();
      } finally {
        await reload(item.id).catch(() => undefined);
        void refresh();
      }
    });
    if (done) {
      setAsking(null);
      setReason("");
    }
  };

  return (
    <div className="stack">
      <p>
        {fix.description}
        {fix.chosen_by ? ` Chosen by ${fix.chosen_by}.` : ""}
      </p>
      {fix.command && <pre className="command">{fix.command}</pre>}
      {fix.rejected_reason && (
        <Problem>
          Exhibit refused the suggested command: {fix.rejected_reason}. Fix this
          one by hand.
        </Problem>
      )}
      {fix.status === "blocked" && (
        <p>
          Blocked by {fix.blocked_by}: {fix.block_reason}
        </p>
      )}
      {trial && (
        <div className="trial">
          <Tag tone={VERDICT[trial.verdict].tone}>
            {VERDICT[trial.verdict].label}
          </Tag>
          <small>Trial on a copy, {when(trial.simulated_at)} UTC</small>
          <table>
            <thead>
              <tr>
                <th>Measured</th>
                <th>Without</th>
                <th>With fix</th>
              </tr>
            </thead>
            <tbody>
              {trial.readings.map((reading) => (
                <tr key={reading.service + reading.metric}>
                  <td>
                    {METRIC[reading.metric] ?? reading.metric}
                    <small>{reading.service}</small>
                  </td>
                  <td>
                    {show(reading.without_command, reading.unit)}
                  </td>
                  <td>
                    {show(reading.with_command, reading.unit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {fix.status === "dry_run_ready" && (
        <Tag tone="good">Safety check passed</Tag>
      )}
      {fix.dry_run_output && waiting && (
        <details className="more" open={fix.status === "pending"}>
          <summary>
            {fix.status === "pending"
              ? "The safety check failed"
              : "What the safety check said"}
          </summary>
          <pre>{fix.dry_run_output}</pre>
        </details>
      )}
      {fix.status === "approved" && <AfterRun item={item} fix={fix} />}

      {(live || fix.status === "approved") && !reviewer && (
        <SignInFirst>
          {live
            ? "Sign in as a reviewer to try, approve or block this fix."
            : "Sign in as a reviewer to check whether it worked."}
        </SignInFirst>
      )}
      {live && needsReview && <p>Review and accept the diagnosis before running the safety check.</p>}
      {live && reviewer && overruled && <p>{lock}</p>}
      {live && reviewer && !asking && (
        <>
          <div className="button-row">
            {simulated && (
              <button
                className="control"
                disabled={Boolean(busy) || overruled}
                onClick={() => act("trial", () => api.trial(item.id, fix.id))}
              >
                {busy === "trial" ? "Trying…" : "Try on a copy"}
              </button>
            )}
            <button
              className="control"
              disabled={Boolean(busy) || overruled || needsReview}
              onClick={() => act("dry", () => api.dryRun(item.id, fix.id))}
            >
              {busy === "dry" ? "Checking…" : "Run safety check"}
            </button>
            <button
              className="control strong"
              disabled={Boolean(busy) || Boolean(lock)}
              onClick={() => {
                setError("");
                setAsking("approve");
              }}
            >
              Approve…
            </button>
            <button
              className="control"
              disabled={Boolean(busy)}
              onClick={() => {
                setError("");
                setAsking("block");
              }}
            >
              Block…
            </button>
          </div>
          {lock && !overruled && <p className="quiet-note">{lock}</p>}
        </>
      )}
      {live && reviewer && asking && (
        <form
          className="confirm"
          onSubmit={(event) => {
            event.preventDefault();
            const text = reason.trim();
            if (asking === "block" && !text)
              return setError("Say why you are blocking it.");
            if (asking === "approve" && failedTrial && !text)
              return setError(
                "The trial didn’t fix the problem. Say why you want to run it anyway.",
              );
            void act(asking, () =>
              asking === "approve"
                ? api.approveAndRun(item.id, fix.id, text)
                : api.block(item.id, fix.id, text),
            );
          }}
        >
          <strong>
            {asking === "block"
              ? "Block this fix?"
              : simulated
                ? "Run this on the practice cluster now?"
                : "Run this on the live cluster now?"}
          </strong>
          {asking === "approve" && (
            <p>Approving runs the command straight away.</p>
          )}
          <label className="field">
            {asking === "block" || failedTrial ? "Why" : "Why (optional)"}
            <textarea
              rows={2}
              maxLength={2000}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <div className="button-row">
            <button
              className="control strong"
              disabled={Boolean(busy) || (asking === "approve" && Boolean(lock))}
            >
              {busy
                ? "Working…"
                : asking === "approve"
                  ? "Approve and run"
                  : "Block it"}
            </button>
            <button
              type="button"
              className="control"
              disabled={Boolean(busy)}
              onClick={() => setAsking(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
      {fix.status === "blocked" && canCheckRecovery(item) && (
        <div className="stack">
          <p>
            Check {item.service} against its alert threshold. The fix stays
            blocked and no orders are changed.
          </p>
          {reviewer && (
            <button
              className="control strong"
              disabled={Boolean(busy)}
              onClick={() =>
                act("recovery", () => api.checkRecovery(item.id, fix.id))
              }
            >
              {busy === "recovery" ? "Taking three readings…" : "Verify service health"}
            </button>
          )}
          {fix.recovery && (
            <p role="status">
              {fix.recovery.below_limit ? "Service healthy" : "Still failing"} at{" "}
              {when(fix.recovery.checked_at)} UTC. {fix.recovery.metric} readings{" "}
              {fix.recovery.values.join(", ")} {fix.recovery.unit}. Each must be
              below {fix.recovery.limit}{fix.recovery.unit}.
            </p>
          )}
        </div>
      )}
      {fix.status === "approved" && reviewer && canCheckRecovery(item) && (
        <button
          className={recovered(fix) ? "control" : "control strong"}
          disabled={Boolean(busy)}
          onClick={() =>
            act("recovery", () => api.checkRecovery(item.id, fix.id))
          }
        >
          {busy === "recovery"
            ? "Taking three readings…"
            : fix.recovery
              ? "Check again"
              : "Check if it worked"}
        </button>
      )}
      <Problem>{error}</Problem>
      <FixOptions item={item} />
      {reviewer && open && open.reason !== "stuck" && (
        <details
          className="more"
          open={!canCheckRecovery(item) || open.reason === "outcome_unknown"}
        >
          <summary>Record what you found yourself</summary>
          <SettleForm open={open} />
        </details>
      )}
      {item.action_log.length > 0 && (
        <details className="more">
          <summary>What was done ({item.action_log.length})</summary>
          <ul>
            {item.action_log.map((entry) => (
              <li key={entry.timestamp + entry.event}>
                {LOG[entry.event]} by {entry.actor}, {when(entry.timestamp)}
                {entry.note ? `: ${entry.note}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
