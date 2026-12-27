import type { EvidenceRecord, Incident, Transaction } from "../types/contracts";
import type { Stage } from "./order-recovery";

export interface ReportSection {
  title: string;
  lines: string[];
}

export const words = (value: string) => value.replaceAll("_", " ");

const SOURCE: Record<string, string> = {
  journal: "the order record",
  prometheus: "the metrics",
  loki: "the logs",
  jaeger: "the request trace",
  kubernetes: "the service status",
};
const LOOKED_FOR: Record<string, string> = {
  errors: "failed requests",
  p95: "response times",
  ready: "readiness",
  restarts: "restarts",
  events: "warnings",
  log_error: "error logs",
  rejection_log: "refusal logs",
  rpc_error: "failed calls",
  server_rejected: "refused calls",
  server_duration: "call times",
  endpoint_mismatch: "address changes",
};
const MODEL: Record<string, string> = {
  unconfigured: "it isn’t set up",
  quota_exhausted: "its usage limit was reached",
  timeout: "it took too long",
  invalid_output: "its answer couldn’t be used",
  unavailable: "it couldn’t be reached",
};

const upper = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const money = (minor: number | null, currency: string) =>
  minor === null
    ? "An unknown amount"
    : new Intl.NumberFormat("en-US", { style: "currency", currency }).format(
        minor / 100,
      );

/** One cause in plain words, such as "shippingservice refused the request". */
export function causeText(service: string, fault: string) {
  switch (fault) {
    case "operation_rejected":
      return `${service} refused the request`;
    case "unavailable":
      return `${service} was unavailable`;
    case "latency":
      return `${service} was too slow`;
    case "bad_endpoint":
      return `${service} was called at the wrong address`;
    default:
      return `${service} had a problem: ${words(fault)}`;
  }
}

/** One reading in plain words. An empty answer and a failed check are different things. */
export function evidenceText({
  source,
  service,
  query,
  status,
  value,
  unit,
}: EvidenceRecord) {
  const sought = LOOKED_FOR[query] ?? words(query);
  if (status === "empty")
    return `Looked for ${sought} from ${service} and found none.`;
  if (status !== "ok") return `Couldn’t check ${sought} for ${service}.`;
  switch (query) {
    case "rejected_before_dispatch":
      return value
        ? `The order record shows ${service} refused the shipment before anything was sent.`
        : "The order record shows the shipment went through.";
    case "errors":
      return `${service} had ${value || "no"} failed ${value === 1 ? "request" : "requests"} in those five minutes, across all orders.`;
    case "ready":
      return `${service} was ${value ? "running and ready" : "not ready"}.`;
    case "rpc_error":
      return `The request trace shows a failed call in ${service}.`;
    case "server_rejected":
      return `The request trace shows ${service} refusing the shipment.`;
    case "log_error":
      return `The logs show an error from ${service}.`;
    case "rejection_log":
      return `The logs show ${service} refusing the shipment.`;
    default:
      return `${upper(SOURCE[source] ?? source)}, ${service}: ${sought} ${value}${unit && unit !== "bool" ? ` ${unit}` : ""}.`;
  }
}

function why({ finding, review }: Incident): string[] {
  if (!finding) return ["Not known yet. The investigation hasn’t finished."];
  const lead = finding.hypotheses.find(
    (cause) => cause.hypothesis_id === finding.lead_id,
  );
  const suggested = lead && causeText(lead.service, lead.fault_type);
  if (review?.decision === "correct" && review.correction)
    return [
      `${causeText(review.correction.service, review.correction.fault_type)}.`,
      `${review.actor_id} set this cause: ${review.reason}`,
    ];
  if (review?.decision === "reject")
    return [
      "No accepted cause.",
      `${review.actor_id} rejected the result: ${review.reason}`,
    ];
  if (suggested) {
    const lines = [`${suggested}.`];
    const needed = finding.sensitivity
      .filter((test) => test.omitted_source && test.outcome !== "stable")
      .map((test) => SOURCE[test.omitted_source!]);
    if (needed.length)
      lines.push(
        `This rests on ${needed.join(" and ")}. Without it, the answer changes or there is no clear cause.`,
      );
    lines.push(
      review?.decision === "confirm"
        ? `${review.actor_id} confirmed this cause: ${review.reason}`
        : "This is the AI’s suggestion, checked against the evidence. Nobody has confirmed it yet.",
    );
    return lines;
  }
  return [
    finding.model_status === "ok"
      ? "The AI looked at the evidence but found no clear cause."
      : `The AI gave no answer because ${MODEL[finding.model_status] ?? words(finding.model_status)}. A person can decide from the evidence.`,
  ];
}

function next(order: Transaction, stage: Stage): ReportSection {
  switch (stage) {
    case "done":
      return {
        title: "How it was put right",
        lines: [
          `One shipment was sent${order.tracking_ref ? `, tracking number ${order.tracking_ref}` : ""}.`,
          "The original payment was kept. The customer was not charged again.",
        ],
      };
    case "check":
      return {
        title: "What happens next",
        lines: [
          "The shipment was requested once, but its result isn’t confirmed yet.",
          "Check the result. Don’t request it again.",
        ],
      };
    case "blocked":
    case "rejected":
      return {
        title: "What happens next",
        lines: [
          stage === "blocked"
            ? "A retry isn’t safe to offer for this order. A person has to check it."
            : "Nothing can be sent until someone accepts a cause.",
        ],
      };
    default:
      if (!order.eligible && stage !== "decide" && stage !== "run")
        return {
          title: "What happens next",
          lines: ["A person has to check this order before anything is sent."],
        };
      return {
        title: "Why a retry is safe",
        lines: [
          "Nothing was shipped, so there is no second parcel.",
          "The payment is already recorded. A retry only ships and can’t charge.",
          "A person has to approve it, and it can be sent only once.",
        ],
      };
  }
}

/** What happened to one refused order, from recorded facts only. No AI text is used. */
export function orderReport(
  item: Incident,
  order: Transaction,
  evidence: EvidenceRecord[],
  stage: Stage,
): ReportSection[] {
  const amount = money(order.amount_minor, order.currency);
  const paid = order.events.filter(
    (event) => event.event_type === "PAYMENT_SUCCEEDED",
  );
  const refused = order.events.find(
    (event) => event.event_type === "SHIPPING_REJECTED",
  );
  const seen = [...new Set(evidence.map(evidenceText))];
  // Checks that ran are in the evidence, with their own result.
  const skipped = (item.finding?.missing_checks ?? [])
    .filter((check) => !check.includes(":"))
    .map((check) => {
      const [service, query] = check.split("/");
      return query
        ? `${LOOKED_FOR[query] ?? words(query)} for ${service}`
        : words(check);
    });
  if (skipped.length) seen.push(`Not checked: ${skipped.join(", ")}.`);

  return [
    {
      title: "What happened",
      lines: [
        paid.length
          ? `A customer paid ${amount}${paid.length > 1 ? `, recorded ${paid.length} times` : ""}.`
          : "No payment is recorded for this order.",
        ...(refused
          ? [
              `${refused.service} then refused the shipment before anything was sent, at ${new Date(refused.observed_at).toLocaleTimeString()}.`,
            ]
          : []),
        ...(stage === "done" ? ["It was shipped later, after approval."] : []),
      ],
    },
    { title: "Why it happened", lines: why(item) },
    ...(seen.length ? [{ title: "What the evidence shows", lines: seen }] : []),
    {
      title: "Money affected",
      lines: [
        stage === "done"
          ? `${amount} was at risk and is now recovered. Nothing is outstanding on this order.`
          : `${amount} is paid but not confirmed as shipped.`,
      ],
    },
    next(order, stage),
  ];
}
