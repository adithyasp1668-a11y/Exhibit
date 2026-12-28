/**
 * What GET /api/v1/recovery returns (backend/app/recovery_api.py), and the rules
 * for showing it. Nothing here is estimated: a value the backend does not know
 * stays null, and a percentage without anything to divide by does too.
 */
import type { ServiceSummary } from "../types/contracts";

export interface Exposure {
  currency: string;
  /** Paid orders without a verified shipment. Not a realized loss. */
  amount_minor: number;
  incomplete_count: number;
  uncertain_count: number;
  eligible_count: number;
  recovered_minor: number;
}
export type BusinessState =
  "open" | "manual_review" | "recovered" | "not_affected" | "unknown";
export type ServiceSource =
  | "shipping_check"
  | "alerts_ended"
  | "recovery_check"
  | "recovery_watch"
  | "reviewer";
export interface IncidentRecovery {
  incident_id: string;
  title: string;
  service: string;
  severity: string;
  status: string;
  opened_at: string | null;
  service_restored_at: string | null;
  service_restored_source: ServiceSource | null;
  service_restored_after_s: number | null;
  business_state: BusinessState;
  business_recovered_at: string | null;
  business_recovered_after_s: number | null;
  /** From the healthy service to the last recovered customer. Null when it is not known. */
  recovery_gap_s: number | null;
  /** Customers still wait, so the gap is only the time so far. */
  recovery_gap_running: boolean;
  orders_open: number;
  oldest_open_order: { transaction_id: string; since: string } | null;
  exposure: Exposure[];
}
export interface TimelineItem {
  occurred_at: string;
  kind:
    | "incident"
    | "alert"
    | "order"
    | "investigation"
    | "review"
    | "action"
    | "service_restored"
    | "business_recovered";
  text: string;
  actor_id: string | null;
  reason: string | null;
  transaction_id: string | null;
  action_id: string | null;
  source: "system" | "gemini" | "openai";
}
export interface IncidentRecoveryDetail extends IncidentRecovery {
  timeline: TimelineItem[];
}
export interface RecoveryStatistics {
  incidents: number;
  services_restored: number;
  businesses_recovered: number;
  waiting_for_business: number;
  average_service_restoration_s: number | null;
  average_business_recovery_s: number | null;
  /** Finished gaps, which the average is made of. */
  recovery_gaps: number;
  average_recovery_gap_s: number | null;
  longest_running_gap_s: number | null;
  orders_affected: number;
  orders_recovered: number;
  orders_open: number;
  orders_uncertain: number;
  fixes_run: number;
  fixes_worked: number;
  fixes_failed: number;
  fixes_unconfirmed: number;
}
export interface RecoveryOverview {
  generated_at: string;
  statistics: RecoveryStatistics;
  exposure: Exposure[];
  items: IncidentRecovery[];
  next_cursor: string | null;
}

/** Whole percent. Only a complete set is 100, and only an empty one is 0. */
export function percent(part: number, whole: number): number | null {
  if (whole <= 0) return null;
  if (part <= 0) return 0;
  if (part >= whole) return 100;
  return Math.min(99, Math.max(1, Math.round((part / whole) * 100)));
}

/** Services with a fresh reading. Stale and unknown ones are counted apart, never as healthy. */
export function serviceHealth(services: ServiceSummary[]) {
  const count = (state: string) =>
    services.filter((service) => service.state === state).length;
  const healthy = count("healthy");
  const measured = healthy + count("degraded");
  const seen = services
    .map((service) => service.last_sample_at)
    .filter((at) => at !== null)
    .sort((a, b) => Date.parse(a) - Date.parse(b));
  return {
    healthy,
    measured,
    known: services.length,
    percent: percent(healthy, measured),
    lastSampleAt: seen.at(-1) ?? null,
  };
}

/** An incident is over once its service is healthy and no customer is known to wait. */
export const isOver = (item: IncidentRecovery) =>
  item.service_restored_at !== null &&
  item.business_state !== "open" &&
  item.business_state !== "manual_review";

const SEVERITY = ["critical", "high", "warning", "medium", "low", "info"];
/** How many incidents there are at each severity, most urgent first. */
export function severities(items: IncidentRecovery[]) {
  const counts = new Map<string, number>();
  for (const { severity } of items)
    counts.set(severity, (counts.get(severity) ?? 0) + 1);
  const rank = (level: string) => {
    const place = SEVERITY.indexOf(level.toLowerCase());
    return place < 0 ? SEVERITY.length : place;
  };
  return [...counts]
    .map(([level, count]) => ({ level, count }))
    .sort((a, b) => rank(a.level) - rank(b.level));
}

/** "45 s", "7 min", "2 h 5 min", "3 days". */
export function span(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 48 * 60) {
    const rest = minutes % 60;
    return `${Math.floor(minutes / 60)} h${rest ? ` ${rest} min` : ""}`;
  }
  return `${Math.round(minutes / 1440)} days`;
}

type Gap = Pick<
  IncidentRecovery,
  | "service_restored_at"
  | "business_state"
  | "recovery_gap_s"
  | "recovery_gap_running"
  | "orders_open"
>;
/** The recovery gap in a few words. Orders are followed live, failing requests only when they are measured. */
export function gapLabel(item: Gap): string {
  if (item.recovery_gap_s === null)
    return item.business_state === "not_affected"
      ? "Nobody waited"
      : item.service_restored_at
        ? "Not known"
        : "Not started";
  const time = span(item.recovery_gap_s);
  if (item.recovery_gap_running)
    return item.orders_open ? `${time} so far` : `At least ${time}`;
  return item.recovery_gap_s ? time : "No extra wait";
}

/** The recovery gap as a sentence, or null when there is nothing to say about it yet. */
export function gapSentence(item: Gap): string | null {
  if (item.recovery_gap_s === null) return null;
  const time = span(item.recovery_gap_s);
  if (item.recovery_gap_running)
    return item.orders_open
      ? `Customers have waited ${time} since the service was healthy again.`
      : `Customers were still waiting ${time} after the service was healthy again, when this was last measured.`;
  return item.recovery_gap_s
    ? `The last customer recovered ${time} after the service was healthy again.`
    : "Customers had recovered by the time the service was shown to be healthy.";
}

export const SERVICE_SOURCE: Record<ServiceSource, string> = {
  shipping_check: "Shown by a shipping health check",
  alerts_ended: "Shown by the last alert ending",
  recovery_check: "Shown by a recovery check",
  recovery_watch: "Shown by watching the service after the fix",
  reviewer: "Recorded by a reviewer",
};
export const BUSINESS_STATE: Record<BusinessState, string> = {
  open: "Customers waiting",
  manual_review: "Needs a person to look",
  recovered: "Customers recovered",
  not_affected: "No customers affected",
  unknown: "Impact unknown",
};

export type MilestoneKey =
  | "detected"
  | "investigating"
  | "cause"
  | "service"
  | "pending"
  | "approved"
  | "verified";
export interface Milestone {
  key: MilestoneKey;
  label: string;
  /** `now` is happening or waits for someone. `skipped` will not be needed. */
  state: "done" | "now" | "waiting" | "skipped" | "unknown";
  /** When it was reached. Null when it was not, or when nothing recorded the time. */
  at: string | null;
  note: string;
  /** The recorded events this step is read from. */
  evidence: TimelineItem[];
}

// The API tells most events apart only by their text (_ORDER, _ACTION, _JOB and _REVIEW in
// recovery_api.py). Incidents with a proposed command use the sentences of cases.py.
const STARTED = /^Investigation started$/;
const ENDED =
  /^(Investigation (finished|failed)|Diagnosed: |Inconclusive investigation)/;
const ACCEPTED = /^(Cause (confirmed|corrected)|Diagnosis (accepted|corrected) by )/;
const REJECTED = /^(Cause rejected|Diagnosis rejected by )/;
const STUCK =
  /^(Shipment refused before it was sent|Nobody knows whether the shipment was sent)$/;
const APPROVED = /^(Shipping retry approved$|Action approved by )/;
const ENDS_APPROVAL = /^Shipping retry (blocked|refused|withdrawn|expired)$/;
const VERIFIED = /^Shipping retry verified$/;

const plural = (count: number, one: string) =>
  `${count} ${one}${count === 1 ? "" : "s"}`;

/**
 * The seven steps from a failure to customers having what they paid for. Steps that
 * were reached come first, in the order they really happened, then what is left.
 */
export function milestones(item: IncidentRecoveryDetail): Milestone[] {
  const events = item.timeline;
  const all = (pattern: RegExp) =>
    events.filter((event) => pattern.test(event.text));
  const from = (event: TimelineItem | undefined) =>
    event ? events.slice(events.indexOf(event)) : [];

  const starts = all(STARTED);
  // A new investigation replaces what was decided about the one before it.
  const current = from(starts.at(-1));
  const ended = current.findLast((event) => ENDED.test(event.text));
  const failed = ended?.text === "Investigation failed";
  const reviews = (starts.length ? current : events).filter(
    ({ text }) => ACCEPTED.test(text) || REJECTED.test(text),
  );
  const review = reviews.at(-1);
  const known = review !== undefined && ACCEPTED.test(review.text);

  const approval = all(APPROVED).at(-1);
  const undone =
    approval?.action_id &&
    from(approval).find(
      (event) =>
        event.action_id === approval.action_id &&
        ENDS_APPROVAL.test(event.text),
    );
  const stuck = all(STUCK);
  const waits =
    item.business_state === "open" || item.business_state === "manual_review";
  const orders = item.exposure.reduce((sum, e) => sum + e.incomplete_count, 0);
  const unclear = item.exposure.reduce((sum, e) => sum + e.uncertain_count, 0);
  const over =
    item.business_state === "recovered" ||
    item.business_state === "not_affected";

  const steps: Milestone[] = [
    {
      key: "detected",
      label: "Incident detected",
      state: "done",
      at: item.opened_at,
      note: `${item.service} was reported.`,
      evidence: events.filter(
        ({ kind, text }) =>
          kind === "alert" || (kind === "incident" && / fires on /.test(text)) ||
          text.startsWith("Incident opened"),
      ),
    },
    {
      key: "investigating",
      label: "Investigation started",
      state: starts.length ? "done" : "waiting",
      at: starts[0]?.occurred_at ?? null,
      note: !starts.length
        ? "Nobody has started an investigation yet."
        : failed
          ? "The latest investigation failed. It can be started again."
          : ended
            ? "The investigation finished."
            : "The investigation is still running.",
      evidence: events.filter(
        ({ text }) => STARTED.test(text) || ENDED.test(text),
      ),
    },
    {
      key: "cause",
      label: "Root cause identified",
      state: known ? "done" : ended && !failed ? "now" : "waiting",
      at: known ? review.occurred_at : null,
      note: known
        ? "A reviewer decided on the cause."
        : review
          ? "The suggested cause was rejected, so the cause is still open."
          : ended && !failed
            ? "The findings wait for a reviewer. Until then a cause is only suspected."
            : "No cause has been reviewed yet.",
      evidence: reviews,
    },
    {
      key: "service",
      label: "Service restored",
      state: item.service_restored_at ? "done" : "waiting",
      at: item.service_restored_at,
      note: item.service_restored_at
        ? item.service_restored_source
          ? `${SERVICE_SOURCE[item.service_restored_source]}.`
          : "The service was shown to be healthy."
        : "Nothing has shown yet that the service is healthy.",
      evidence: events.filter(({ kind }) => kind === "service_restored"),
    },
    {
      key: "pending",
      label: "Transactions pending",
      state: waits
        ? "now"
        : item.business_state === "recovered"
          ? "done"
          : item.business_state === "not_affected"
            ? "skipped"
            : "unknown",
      at: waits || item.business_state === "recovered"
        ? (stuck[0]?.occurred_at ?? null)
        : null,
      note: waits
        ? orders
          ? `${plural(orders, "paid order")} without a verified shipment${
              unclear ? `, ${unclear} with an unclear outcome` : ""
            }.`
          : item.business_state === "manual_review"
            ? "The records disagree, so a person has to look."
            : "Customers’ requests are still failing."
        : item.business_state === "recovered"
          ? "Nothing is waiting any more."
          : item.business_state === "not_affected"
            ? "No customer was affected."
            : "Nothing links this incident to customers.",
      evidence: stuck,
    },
    {
      key: "approved",
      label: "Recovery approved",
      state:
        approval && !undone ? "done" : over ? "skipped" : "waiting",
      at: approval && !undone ? approval.occurred_at : null,
      note: undone
        ? "The last approval no longer counts. A new one is needed."
        : approval
          ? "A person approved the recovery step."
          : over
            ? "No recovery step had to be approved."
            : "No recovery step has been approved.",
      evidence: events.filter(
        ({ kind, text }) => kind === "action" || APPROVED.test(text),
      ),
    },
    {
      key: "verified",
      label: "Recovery verified",
      state:
        item.business_state === "recovered"
          ? "done"
          : item.business_state === "not_affected"
            ? "skipped"
            : "waiting",
      at: item.business_recovered_at,
      note:
        item.business_state === "recovered"
          ? item.exposure.length
            ? "Every affected order was verified."
            : "Customers’ requests stopped failing."
          : item.business_state === "not_affected"
            ? "There was nothing to recover for customers."
            : "Not verified. A healthy service alone does not prove this.",
      evidence: events.filter(
        ({ kind, text }) =>
          kind === "business_recovered" || VERIFIED.test(text),
      ),
    },
  ];
  const reached = steps
    .filter((step) => step.at !== null)
    .sort((a, b) => Date.parse(a.at!) - Date.parse(b.at!));
  return [...reached, ...steps.filter((step) => step.at === null)];
}
