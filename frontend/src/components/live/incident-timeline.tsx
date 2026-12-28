"use client";
import { useEffect } from "react";
import {
  Check,
  ChevronDown,
  CircleDashed,
  CircleHelp,
  Hourglass,
  Minus,
  type LucideIcon,
} from "lucide-react";
import { exhibitApi } from "@/lib/api";
import { formatUtcTimestamp } from "@/lib/format";
import { plainCauses } from "@/lib/live/cases";
import {
  gapSentence,
  isOver,
  milestones,
  span,
  type IncidentRecoveryDetail,
  type Milestone,
  type TimelineItem,
} from "@/lib/recovery";
import { Problem } from "./bits";
import { Freshness } from "./freshness";
import { useLoad, useSignIn } from "./provider";

const STATE: Record<Milestone["state"], { icon: LucideIcon; label: string }> = {
  done: { icon: Check, label: "Reached" },
  now: { icon: Hourglass, label: "Happening now" },
  waiting: { icon: CircleDashed, label: "Not reached yet" },
  skipped: { icon: Minus, label: "Not needed" },
  unknown: { icon: CircleHelp, label: "Not known" },
};

function Events({ items }: { items: TimelineItem[] }) {
  return (
    <ul className="event-list">
      {items.map((event, index) => (
        <li key={index}>
          <time dateTime={event.occurred_at}>
            {formatUtcTimestamp(event.occurred_at)}
          </time>
          <p>{plainCauses(event.text)}</p>
          {(event.actor_id || event.source !== "system") && (
            <small>By {event.actor_id ?? (event.source === "openai" ? "OpenAI" : "Gemini")}</small>
          )}
          {event.reason && <small>Reason: {event.reason}</small>}
          {event.transaction_id && (
            <small>
              Order <code>{event.transaction_id}</code>
            </small>
          )}
          {event.action_id && (
            <small>
              Recovery step <code>{event.action_id}</code>
            </small>
          )}
        </li>
      ))}
    </ul>
  );
}

export function Milestones({ item }: { item: IncidentRecoveryDetail }) {
  const opened = Date.parse(item.opened_at ?? "");
  const gap = gapSentence(item);
  return (
    <>
      {gap && (
        <p className="quiet-note">
          <strong>Recovery gap:</strong> {gap}
          {item.oldest_open_order &&
            ` ${item.orders_open} ${item.orders_open === 1 ? "order is" : "orders are"} open, the oldest since ${formatUtcTimestamp(item.oldest_open_order.since)}.`}
        </p>
      )}
      <ol className="milestones">
        {milestones(item).map((step) => {
          const { icon: Icon, label } = STATE[step.state];
          const after = step.at ? (Date.parse(step.at) - opened) / 1000 : NaN;
          return (
            <li key={step.key} data-state={step.state}>
              <span className="milestone-mark">
                <Icon size={14} aria-hidden="true" />
              </span>
              <div>
                <h3>{step.label}</h3>
                <p className="milestone-when">
                  {step.at ? (
                    <>
                      <time dateTime={step.at}>
                        {formatUtcTimestamp(step.at)}
                      </time>
                      {step.key !== "detected" && after > 0 && (
                        <span>{span(after)} after detection</span>
                      )}
                      {step.state !== "done" && <span>{label}</span>}
                    </>
                  ) : step.state === "done" ? (
                    "Reached, but the time was not recorded"
                  ) : (
                    label
                  )}
                </p>
                <p>{step.note}</p>
                {step.evidence.length > 0 && (
                  <details className="evidence-panel">
                    <summary>
                      Show the {step.evidence.length === 1 ? "record" : `${step.evidence.length} records`}
                      <ChevronDown size={14} aria-hidden="true" />
                    </summary>
                    <Events items={step.evidence} />
                  </details>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {item.timeline.length > 0 && (
        <details className="evidence-panel">
          <summary>
            Everything that was recorded ({item.timeline.length})
            <ChevronDown size={14} aria-hidden="true" />
          </summary>
          <Events items={item.timeline} />
        </details>
      )}
    </>
  );
}

const EVERY = 10_000;

/** One incident from failure to recovered customers, refreshed while it is open. */
export function IncidentTimeline({ id }: { id: string }) {
  const { reviewer } = useSignIn();
  const { data, last, error, reload } = useLoad(reviewer ? id : null, () =>
    exhibitApi.incidentRecovery(id),
  );
  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(() => !document.hidden && reload(), EVERY);
    return () => clearInterval(timer);
  }, [reviewer, reload]);
  const item = data ?? last;
  if (!item)
    return error ? (
      <div className="stack">
        <Problem>{error}</Problem>
        <button className="control" onClick={reload}>
          Try again
        </button>
      </div>
    ) : (
      <div className="loading-lines" role="status">
        <span>Loading the timeline…</span>
        <i />
        <i />
        <i />
      </div>
    );
  return (
    <div className="incident-timeline">
      {error ? (
        <Problem>{error} You’re seeing the last timeline received.</Problem>
      ) : isOver(item) ? (
        <Freshness kind="history">This incident is over</Freshness>
      ) : (
        <Freshness kind="live">Refreshes every 10 seconds</Freshness>
      )}
      <Milestones item={item} />
    </div>
  );
}
