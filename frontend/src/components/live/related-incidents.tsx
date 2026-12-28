"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { Panel } from "@/components/workspace/common";
import { alertTitle, when } from "@/lib/live/cases";
import { request } from "@/lib/live/client";
import {
  linkChoices,
  linkState,
  type RelatedIncident,
} from "@/lib/live/links";
import type { Case } from "@/lib/live/types";
import { Problem, SignInFirst, Tag } from "./bits";
import { EvidenceChips } from "./evidence";
import { useAction, useLoad, useSignIn } from "./provider";

function Related({
  item,
  caseId,
  onOpen,
  onChange,
}: {
  item: RelatedIncident;
  caseId: string;
  onOpen: (id: string) => void;
  onChange: () => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run, setError } = useAction();
  const [choice, setChoice] = useState("");
  const [reason, setReason] = useState("");
  const [tone, label] = linkState(item);
  const mine = item.records
    .filter((record) => record.incident_id === caseId)
    .map((record) => record.exhibit_id);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!reason.trim())
      return setError("Say why. It is saved with your decision.");
    const saved = await run("link", () =>
      request(
        `/api/incidents/${encodeURIComponent(caseId)}/links/${encodeURIComponent(item.incident_id)}/review`,
        {
          method: "POST",
          body: JSON.stringify({ decision: choice, reason: reason.trim() }),
        },
      ),
    );
    if (saved) {
      setChoice("");
      setReason("");
      onChange();
    }
  }

  return (
    <article className="check-item">
      <h3>
        <Link href={`/incidents/${item.incident_id}`}>
          {alertTitle(item.alert_name)}
        </Link>
      </h3>
      <Tag tone={tone}>{label}</Tag>
      <p className="quiet-note">
        {item.service}, opened {when(item.firing_time)} UTC
      </p>
      {item.change && (
        <p>
          <strong>Suspected change:</strong> {item.change.setting} on{" "}
          {item.change.service}, from <code>{item.change.before}</code> to{" "}
          <code>{item.change.after}</code>
        </p>
      )}
      {item.why.map((line) => (
        <p key={line}>{line}</p>
      ))}
      <EvidenceChips ids={mine} onOpen={onOpen} />
      {item.decided_by && (
        <p className="quiet-note">
          Decided by {item.decided_by}: {item.reason}
        </p>
      )}
      {!reviewer ? (
        <SignInFirst>Sign in to decide if these belong together.</SignInFirst>
      ) : (
        <form className="stack" onSubmit={save}>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Your decision">
            {linkChoices(item.state).map((option) => (
              <button
                key={option.decision}
                type="button"
                className="control"
                aria-pressed={choice === option.decision}
                onClick={() =>
                  setChoice(choice === option.decision ? "" : option.decision)
                }
              >
                {option.label}
              </button>
            ))}
          </div>
          {choice && (
            <>
              <label className="field">
                Why?
                <input
                  value={reason}
                  maxLength={2000}
                  onChange={(event) => setReason(event.target.value)}
                />
              </label>
              <button className="control" disabled={Boolean(busy)}>
                Save decision
              </button>
            </>
          )}
        </form>
      )}
      <Problem>{error}</Problem>
    </article>
  );
}

/** Other incidents with the same cause. Nothing is shown when there are none. */
export function RelatedIncidents({
  item,
  onOpen,
}: {
  item: Case;
  onOpen: (id: string) => void;
}) {
  const { data, last, error, reload } = useLoad(
    `${item.id}:${item.status}`,
    () =>
      request<RelatedIncident[]>(
        `/api/incidents/${encodeURIComponent(item.id)}/links`,
      ),
  );
  useEffect(() => {
    const timer = setInterval(reload, 30_000);
    return () => clearInterval(timer);
  }, [reload]);
  const found = data ?? last ?? [];
  if (!found.length && !error) return null;
  return (
    <Panel title="Related incidents">
      <div className="panel-copy">
        <Problem>{error}</Problem>
        {found.some((other) => other.state === "linked") && (
          <p className="quiet-note">
            Only one fix can run at a time across incidents with the same cause.
            Each one still has to recover by itself.
          </p>
        )}
        {found.map((other) => (
          <Related
            key={other.incident_id}
            item={other}
            caseId={item.id}
            onOpen={onOpen}
            onChange={reload}
          />
        ))}
      </div>
    </Panel>
  );
}
