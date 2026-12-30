"use client";
import { useState } from "react";
import { api } from "@/lib/live/client";
import { causeLabel, causeTypes, when } from "@/lib/live/cases";
import type { Case, Review } from "@/lib/live/types";
import { Problem, SignInFirst } from "./bits";
import { useAction, useLive, useSignIn } from "./provider";

const CHOICES: {
  id: Review["decision"];
  label: string;
  save: string;
  past: string;
}[] = [
  {
    id: "accept",
    label: "Accept",
    save: "Accept this cause",
    past: "Accepted",
  },
  {
    id: "correct",
    label: "Correct",
    save: "Save the real cause",
    past: "Corrected",
  },
  {
    id: "reject",
    label: "Reject",
    save: "Reject this cause",
    past: "Rejected",
  },
];

/** The cause is only a suggestion until a person accepts, corrects or rejects it. */
export function ReviewForm({ item }: { item: Case }) {
  const { put, reload } = useLive();
  const { reviewer } = useSignIn();
  const { busy, error, run, setError } = useAction();
  const top = item.causes[0];
  const [decision, setDecision] = useState<Review["decision"]>("accept");
  const [reason, setReason] = useState("");
  const [service, setService] = useState(top?.service ?? item.service);
  const [type, setType] = useState(top?.cause_type ?? "latency");
  const [summary, setSummary] = useState("");
  const [changing, setChanging] = useState(false);
  const last = item.reviews[0];
  const choice = CHOICES.find((option) => option.id === decision)!;
  const services = [
    ...new Set([
      item.service,
      ...item.causes.map((cause) => cause.service),
      ...item.tool_log.flatMap((step) =>
        (step.edges ?? []).flatMap((edge) => [edge.caller, edge.callee]),
      ),
    ]),
  ].sort();

  if (!top)
    return (
      <p className="quiet-note">
        {item.status === "investigating"
          ? "You can review the cause when the investigation finishes."
          : "There is no cause to review yet."}
      </p>
    );

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!reason.trim())
      return setError("Say why. It is saved with your decision.");
    if (decision === "correct" && !summary.trim())
      return setError("Describe what really happened.");
    const saved = await run("save", async () => {
      try {
        const updated = await api.review(
          item.id,
          decision,
          reason.trim(),
          decision === "correct"
            ? { service, cause_type: type, summary: summary.trim() }
            : undefined,
        );
        put(updated);
      } catch (error) {
        // A lost response may follow a successful review. Read the case, never resend.
        await reload(item.id).catch(() => undefined);
        throw error;
      }
    });
    if (saved) {
      setReason("");
      setSummary("");
      setChanging(false);
    }
  }

  return (
    <div className="stack">
      {last && (
        <div className="decision" data-decision={last.decision}>
          <strong>
            {CHOICES.find((option) => option.id === last.decision)?.past} by{" "}
            {last.reviewer}
          </strong>
          <small>{when(last.timestamp)} UTC</small>
          <p>{last.reason}</p>
          {last.corrected_cause && (
            <p>
              Real cause: {last.corrected_cause.service},{" "}
              {causeLabel(last.corrected_cause.cause_type).toLowerCase()}.{" "}
              {last.corrected_cause.summary}
            </p>
          )}
        </div>
      )}
      {!reviewer ? (
        <SignInFirst>
          {last
            ? "Sign in to change this decision."
            : "Is this the right cause? Sign in as a reviewer to decide."}
        </SignInFirst>
      ) : last && !changing ? (
        <button className="control" onClick={() => setChanging(true)}>
          Change this decision
        </button>
      ) : (
        <form className="stack" onSubmit={save} noValidate>
          <p className="quiet-note">
            Compare the timing and service in Evidence with the suggested cause.
            Accept if they support it, correct it if you know the cause, or
            reject it if the evidence contradicts it. If unsure, leave it for
            another reviewer. Saving this decision won’t run a fix.
          </p>
          <div className="choice" role="group" aria-label="Your decision">
            {CHOICES.map((option) => (
              <button
                type="button"
                key={option.id}
                aria-pressed={decision === option.id}
                onClick={() => {
                  setDecision(option.id);
                  setError("");
                }}
              >
                {option.label}
              </button>
            ))}
          </div>
          {decision === "correct" && (
            <>
              <label className="field">
                Service that really failed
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
                What went wrong with it
                <select
                  value={type}
                  onChange={(event) => setType(event.target.value)}
                >
                  {causeTypes.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                What happened
                <textarea
                  rows={2}
                  maxLength={1000}
                  value={summary}
                  onChange={(event) => setSummary(event.target.value)}
                />
              </label>
            </>
          )}
          <label className="field">
            What evidence supports your decision?
            <textarea
              rows={2}
              maxLength={2000}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <Problem>{error}</Problem>
          <button className="control strong" disabled={Boolean(busy)}>
            {busy ? "Saving…" : choice.save}
          </button>
        </form>
      )}
      {item.reviews.length > 1 && (
        <details className="more">
          <summary>Earlier decisions ({item.reviews.length - 1})</summary>
          <ul>
            {item.reviews.slice(1).map((review) => (
              <li key={review.timestamp}>
                {CHOICES.find((o) => o.id === review.decision)?.past} by{" "}
                {review.reviewer}, {when(review.timestamp)}: {review.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
