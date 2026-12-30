"use client";
import { useState } from "react";
import Link from "next/link";
import { causeLabel } from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import type { LabAnswer } from "@/lib/live/types";
import { Problem, SignInFirst } from "./bits";
import { useAction, useLive, useLoad, useSignIn } from "./provider";

/** Breaks the practice shop on purpose, to try Exhibit without real damage. */
export function Lab() {
  const { config, refresh } = useLive();
  const { reviewer } = useSignIn();
  const usable = config?.data_source === "simulated" &&
    Boolean(reviewer?.roles.includes("lab_operator"));
  const lab = useLoad(usable ? reviewer!.name : null, api.lab);
  const { busy, error, run } = useAction();
  const [choice, setChoice] = useState("blind");
  const [answer, setAnswer] = useState<LabAnswer | null>(null);
  if (!config) return <p className="quiet-note">Waiting for the backend.</p>;
  if (config.data_source !== "simulated")
    return (
      <p className="quiet-note">
        Practice only works with the built-in practice shop. This backend is
        watching a live cluster, so nothing can be broken from here.
      </p>
    );
  if (!reviewer)
    return (
      <SignInFirst>
        Break the practice shop on purpose and see if Exhibit finds out why. Sign
        in as a reviewer first.
      </SignInFirst>
    );
  if (!reviewer.roles.includes("lab_operator"))
    return (
      <p className="quiet-note">
        Practice needs the lab operator role. Ask your administrator to add{" "}
        <code>{reviewer.name}:lab_operator</code> to <code>EXHIBIT_ROLES</code>{" "}
        on the server, along with your other roles.
      </p>
    );
  const act = (name: string, work: () => Promise<unknown>) =>
    void run(name, async () => {
      await work();
      lab.reload();
      await refresh();
    });
  const state = lab.data;
  return (
    <div className="stack">
      {lab.loading && !state && <p className="quiet-note">Loading…</p>}
      <Problem>{lab.error}</Problem>
      {state && !state.active && (
        <>
          <p>
            Pick a fault. It breaks only the practice shop and opens an incident
            for it.
          </p>
          <div className="button-row">
            <select
              aria-label="Fault"
              value={choice}
              onChange={(event) => setChoice(event.target.value)}
            >
              <option value="blind">Surprise me</option>
              {Object.entries(state.options).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <button
              className="control strong"
              disabled={Boolean(busy)}
              onClick={() => {
                setAnswer(null);
                act("start", () => api.startLab(choice));
              }}
            >
              {busy === "start" ? "Breaking it…" : "Break it"}
            </button>
          </div>
        </>
      )}
      {state?.active && (
        <>
          <p>
            A practice fault is running.{" "}
            {state.incident && (
              <Link className="text-link" href={`/incidents/${state.incident}`}>
                Open its incident
              </Link>
            )}
          </p>
          <div className="button-row">
            <button
              className="control"
              disabled={Boolean(busy) || !state.can_reveal}
              onClick={() =>
                void run("reveal", async () =>
                  setAnswer(await api.labAnswer(state.incident!)),
                )
              }
            >
              Show the real cause
            </button>
            <button
              className="control"
              disabled={Boolean(busy) || state.status === "investigating"}
              onClick={() => {
                setAnswer(null);
                act("clear", () => api.clearLab(state.incident ?? "orphan"));
              }}
            >
              {busy === "clear" ? "Repairing…" : "Repair the shop"}
            </button>
            <button className="control" onClick={lab.reload}>
              Refresh
            </button>
          </div>
          {!state.can_reveal && (
            <p className="quiet-note">
              The real cause stays hidden until Exhibit has given its own answer.
            </p>
          )}
        </>
      )}
      {answer && (
        <div className="decision" role="status">
          <strong>
            {answer.inconclusive
              ? "Exhibit wasn’t sure"
              : answer.rank === 1
                ? "Exhibit got it right"
                : answer.rank
                  ? `Exhibit had it as guess ${answer.rank}`
                  : "Exhibit missed it"}
          </strong>
          <p>
            {answer.name}: {answer.service},{" "}
            {causeLabel(answer.cause_type).toLowerCase()}.
          </p>
        </div>
      )}
      <Problem>{error}</Problem>
    </div>
  );
}
