"use client";
import { Panel } from "@/components/workspace/common";
import { when } from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import type { Automation, Autopilot, Case } from "@/lib/live/types";
import { Problem, SignInFirst, Tag } from "./bits";
import { useAction, useLoad, useSignIn } from "./provider";

const RESULT = {
  working: { tone: "busy", label: "Working on it" },
  watching: { tone: "busy", label: "Checking the result" },
  fixed: { tone: "good", label: "Fixed by Exhibit" },
  handed_over: { tone: "act", label: "Over to you" },
} as const;

function intro({ status, step }: Automation) {
  switch (status) {
    case "working":
      return `${step}…`;
    case "watching":
      return "Exhibit deployed the fix and is checking the service for five minutes.";
    case "fixed":
      return "Exhibit found the cause, deployed the fix and saw the service recover. No person approved it.";
    case "handed_over":
      return "Exhibit stopped here because a person has to decide.";
  }
}

/** What Exhibit did with this incident by itself, and which limits it checked. */
export function AutomationPanel({ item }: { item: Case }) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const auto = item.automation;
  if (!auto) return null;
  return (
    <Panel
      title="Automatic fix"
      action={
        <Tag tone={RESULT[auto.status].tone}>{RESULT[auto.status].label}</Tag>
      }
    >
      <div className="panel-copy stack">
        <p>{intro(auto)}</p>
        {auto.reason && <p>{auto.reason}</p>}
        {auto.checks.length > 0 && (
          <details className="more" open={auto.status === "handed_over"}>
            <summary>
              Limits checked ({auto.checks.filter((check) => check.ok).length}{" "}
              of {auto.checks.length} met)
            </summary>
            <ul>
              {auto.checks.map((check) => (
                <li key={check.label}>
                  <strong>
                    {check.label}: {check.ok ? "met" : "not met"}.
                  </strong>{" "}
                  {check.detail}
                </li>
              ))}
            </ul>
          </details>
        )}
        {auto.status === "working" && reviewer && (
          <div className="button-row">
            <button
              className="control"
              disabled={Boolean(busy)}
              onClick={() => void run("stop", () => api.stopAutopilot())}
            >
              {busy ? "Stopping…" : "Stop automatic fixes"}
            </button>
          </div>
        )}
        <Problem>{error}</Problem>
      </div>
    </Panel>
  );
}

function summary(state: Autopilot) {
  if (!state.available)
    return "Not set up. A person approves every fix. Set EXHIBIT_AUTOPILOT=1 on the backend to use automatic fixes.";
  return state.running
    ? "On. Exhibit deploys a fix by itself when every limit below is met, and calls a person when one is not."
    : "Stopped. A person approves every fix.";
}

/** Turns automatic fixes on and off, and lists their limits. */
export function AutopilotSettings() {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const { data, error: failed, reload } = useLoad(
    reviewer ? `autopilot:${reviewer.name}` : null,
    api.autopilot,
  );
  const change = async (work: () => Promise<unknown>) => {
    if (await run("switch", work)) reload();
  };
  return (
    <Panel title="Automatic fixes">
      <div className="case-body">
        {!reviewer && (
          <SignInFirst>Sign in to see or change automatic fixes.</SignInFirst>
        )}
        <Problem>{failed ?? error}</Problem>
        {data && (
          <>
            <p>{summary(data)}</p>
            {data.available && (
              <>
                <div className="button-row">
                  <button
                    className={data.running ? "control" : "control strong"}
                    disabled={Boolean(busy)}
                    onClick={() =>
                      void change(
                        data.running ? api.stopAutopilot : api.resumeAutopilot,
                      )
                    }
                  >
                    {data.running
                      ? "Stop automatic fixes"
                      : "Turn on automatic fixes"}
                  </button>
                </div>
                {data.changed_at && (
                  <p className="quiet-note">
                    {data.running ? "Turned on" : "Stopped"} by{" "}
                    {data.changed_by}, {when(data.changed_at)} UTC. A command
                    that is already running finishes. Turning it on covers new
                    alerts only.
                  </p>
                )}
              </>
            )}
            <details className="more" open={data.running}>
              <summary>Limits</summary>
              <ul>
                {data.limits.map((limit) => (
                  <li key={limit}>{limit}</li>
                ))}
              </ul>
            </details>
          </>
        )}
      </div>
    </Panel>
  );
}
