"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CircleCheck,
  Clock,
  Hourglass,
  PackageX,
  RotateCw,
  Server,
  Siren,
  Users,
  Wallet,
} from "lucide-react";
import { Problem, Tag } from "@/components/live/bits";
import { Freshness } from "@/components/live/freshness";
import { IncidentTimeline } from "@/components/live/incident-timeline";
import { useLive, useLoad, useSignIn } from "@/components/live/provider";
import { exhibitApi } from "@/lib/api";
import { formatMinorCurrency, formatUtcTimestamp } from "@/lib/format";
import { alertTitle, sentence, when, type Tone } from "@/lib/live/cases";
import {
  BUSINESS_STATE,
  gapLabel,
  isOver,
  percent,
  SERVICE_SOURCE,
  serviceHealth,
  severities,
  span,
  type BusinessState,
  type Exposure,
  type IncidentRecovery,
  type RecoveryOverview,
} from "@/lib/recovery";
import { Blank, Heading, Metrics, Panel } from "./common";

const EVERY = 10_000;
/** Service health asks Jaeger, which can take a few seconds. */
const HEALTH_EVERY = 30_000;
const MOST_PAGES = 10;

const TONE: Record<BusinessState, Tone> = {
  open: "act",
  manual_review: "bad",
  recovered: "good",
  not_affected: "quiet",
  unknown: "quiet",
};

/** The figures, with every incident rather than only the first page. */
async function readAll(): Promise<RecoveryOverview> {
  const first = await exhibitApi.recovery();
  const items = new Map(first.items.map((item) => [item.incident_id, item]));
  let cursor = first.next_cursor;
  for (let page = 1; cursor && page < MOST_PAGES; page++) {
    const next = await exhibitApi.recovery(cursor);
    for (const item of next.items) items.set(item.incident_id, item);
    cursor = next.next_cursor;
  }
  return { ...first, items: [...items.values()], next_cursor: cursor };
}

function usePolled<T>(name: string, every: number, load: () => Promise<T>) {
  const { reviewer } = useSignIn();
  const state = useLoad(reviewer ? `${name}:${reviewer.name}` : null, load);
  const { reload } = state;
  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(() => !document.hidden && reload(), every);
    return () => clearInterval(timer);
  }, [reviewer, reload, every]);
  return state;
}

const waits = (item: IncidentRecovery) =>
  item.business_state === "open" || item.business_state === "manual_review";

/** Amounts in different currencies are listed, never added up. */
const amounts = (exposure: Exposure[], pick: "amount_minor" | "recovered_minor") =>
  exposure.length
    ? exposure
        .map((row) => formatMinorCurrency(row[pick], row.currency))
        .join(" + ")
    : null;

function Gauge({
  title,
  icon: Icon,
  value,
  summary,
  children,
}: {
  title: string;
  icon: typeof Server;
  value: number | null;
  summary: string;
  children: React.ReactNode;
}) {
  return (
    <section className="gauge">
      <h2>
        <Icon size={17} aria-hidden="true" /> {title}
      </h2>
      <output>{value === null ? "Not known" : `${value}%`}</output>
      <div
        className="gauge-bar"
        data-unknown={value === null || undefined}
        aria-hidden="true"
      >
        <i style={{ width: `${value ?? 0}%` }} />
      </div>
      <strong>{summary}</strong>
      <p>{children}</p>
    </section>
  );
}

function Infrastructure() {
  const { data, last, error } = usePolled("services", HEALTH_EVERY, () =>
    exhibitApi.listServices(),
  );
  const services = data ?? last;
  const health = services && serviceHealth(services.items);
  const summary = !health
    ? error
      ? "Service health could not be read"
      : "Reading service health…"
    : health.measured
      ? `${health.healthy} of ${health.measured} measured services are healthy`
      : "No service was measured in the last minute";
  return (
    <Gauge
      title="Infrastructure health"
      icon={Server}
      // Readings older than the last refresh say nothing about now.
      value={error ? null : (health?.percent ?? null)}
      summary={error && health ? "Service health could not be refreshed" : summary}
    >
      {error ??
        (health
          ? `${health.known} ${health.known === 1 ? "service is" : "services are"} known. ${
              health.known > health.measured
                ? `${health.known - health.measured} without a fresh reading ${health.known - health.measured === 1 ? "is" : "are"} left out. `
                : ""
            }${health.lastSampleAt ? `Last reading ${formatUtcTimestamp(health.lastSampleAt)}.` : "Readings are taken during investigations."}`
          : "Only readings from the last minute count.")}
    </Gauge>
  );
}

function Row({
  item,
  chosen,
  onChoose,
}: {
  item: IncidentRecovery;
  chosen: boolean;
  onChoose: () => void;
}) {
  return (
    <tr aria-selected={chosen}>
      <td>
        <button className="row-pick" aria-pressed={chosen} onClick={onChoose}>
          <strong>{alertTitle(item.title)}</strong>
          <small>
            {item.service}, opened {when(item.opened_at)} UTC
          </small>
        </button>
      </td>
      <td>
        <span className="severity" data-level={item.severity}>
          {sentence(item.severity)}
        </span>
      </td>
      <td>
        {item.service_restored_at ? (
          <>
            <Tag tone="good">After {span(item.service_restored_after_s)}</Tag>
            <small>{when(item.service_restored_at)} UTC</small>
          </>
        ) : (
          <Tag tone="wait">Not shown yet</Tag>
        )}
      </td>
      <td>
        <Tag tone={TONE[item.business_state]}>
          {item.business_state === "recovered" &&
          item.business_recovered_after_s !== null
            ? `After ${span(item.business_recovered_after_s)}`
            : BUSINESS_STATE[item.business_state]}
        </Tag>
        {item.business_recovered_at && (
          <small>{when(item.business_recovered_at)} UTC</small>
        )}
        {item.recovery_gap_s !== null && (
          <small>Gap: {gapLabel(item)}</small>
        )}
      </td>
      <td>{amounts(item.exposure, "amount_minor") ?? "No orders"}</td>
    </tr>
  );
}

function Chosen({ item }: { item: IncidentRecovery }) {
  const { cases } = useLive();
  // Incidents that only came in through the alert webhook have no page of their own.
  const page = cases?.some((other) => other.id === item.incident_id);
  return (
    <Panel
      title={alertTitle(item.title)}
      action={
        page && (
          <Link className="text-link" href={`/incidents/${item.incident_id}`}>
            Open incident <ArrowRight size={14} />
          </Link>
        )
      }
    >
      <div className="case-body">
        <dl className="facts">
          <div>
            <dt>Severity</dt>
            <dd className="severity" data-level={item.severity}>
              {item.severity}
            </dd>
          </div>
          <div>
            <dt>Service restoration time</dt>
            <dd>{span(item.service_restored_after_s)}</dd>
          </div>
          <div>
            <dt>Business recovery time</dt>
            <dd>{span(item.business_recovered_after_s)}</dd>
          </div>
          <div>
            <dt>Recovery gap</dt>
            <dd>{gapLabel(item)}</dd>
          </div>
          <div>
            <dt>Money still at risk</dt>
            <dd>{amounts(item.exposure, "amount_minor") ?? "—"}</dd>
          </div>
          <div>
            <dt>Money recovered</dt>
            <dd>{amounts(item.exposure, "recovered_minor") ?? "—"}</dd>
          </div>
        </dl>
        {item.service_restored_source && (
          <p className="quiet-note">
            Service restored: {SERVICE_SOURCE[item.service_restored_source].toLowerCase()}.
          </p>
        )}
        <IncidentTimeline key={item.incident_id} id={item.incident_id} />
      </div>
    </Panel>
  );
}

function Incidents({ data }: { data: RecoveryOverview }) {
  const [view, setView] = useState<"open" | "over">();
  const [picked, setPicked] = useState("");
  // Waiting customers first. Both parts keep the backend's order, newest first.
  const open = data.items
    .filter((item) => !isOver(item))
    .sort((a, b) => Number(waits(b)) - Number(waits(a)));
  const over = data.items.filter(isOver);
  // Start where there is something to see.
  const shown = view ?? (open.length ? "open" : "over");
  const list = shown === "open" ? open : over;
  const chosen = list.find((item) => item.incident_id === picked) ?? list[0];
  return (
    <>
      <Panel
        title="Incidents"
        action={
          <div className="choice" role="group" aria-label="Which incidents">
            <button
              aria-pressed={shown === "open"}
              onClick={() => setView("open")}
            >
              Open now ({open.length})
            </button>
            <button
              aria-pressed={shown === "over"}
              onClick={() => setView("over")}
            >
              History ({over.length})
            </button>
          </div>
        }
      >
        {list.length ? (
          <div className="table-scroll recovery-table">
            <table>
              <thead>
                <tr>
                  <th>Incident</th>
                  <th>Severity</th>
                  <th>Service restored</th>
                  <th>Business recovered</th>
                  <th>Money at risk</th>
                </tr>
              </thead>
              <tbody>
                {list.map((item) => (
                  <Row
                    key={item.incident_id}
                    item={item}
                    chosen={item === chosen}
                    onChoose={() => setPicked(item.incident_id)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Blank
            title={
              shown === "open" ? "Nothing is open" : "No finished incidents yet"
            }
          >
            {shown === "open"
              ? "Every incident has a healthy service and no customer known to be waiting."
              : "An incident moves here once its service is healthy and no customer is known to be waiting."}
          </Blank>
        )}
        {data.next_cursor && (
          <p className="quiet-note">
            The newest {data.items.length} incidents are listed. The averages
            and order figures cover all of them.
          </p>
        )}
      </Panel>
      {chosen && <Chosen item={chosen} />}
    </>
  );
}

function Figures({ data }: { data: RecoveryOverview }) {
  const figures = data.statistics;
  const open = data.items.filter((item) => !isOver(item));
  const levels = severities(open);
  const has = figures.orders_affected > 0;
  // Without a recorded order the impact is unknown, so a zero would say too much.
  const counted = (value: number) => (has || data.exposure.length ? value : null);
  return (
    <>
      <div className="gauges">
        <Infrastructure />
        <Gauge
          title="Business recovery"
          icon={Users}
          value={percent(figures.orders_recovered, figures.orders_affected)}
          summary={
            has
              ? `${figures.orders_recovered} of ${figures.orders_affected} affected orders are verified`
              : "No affected order was recorded"
          }
        >
          An order counts once its shipment is verified. A healthy service is
          not enough.
        </Gauge>
      </div>
      {figures.waiting_for_business > 0 && (
        <p className="recovery-gap" role="status">
          <Hourglass size={17} aria-hidden="true" />
          <span>
            <strong>
              {figures.waiting_for_business === 1
                ? "1 incident has a healthy service while customers still wait."
                : `${figures.waiting_for_business} incidents have a healthy service while customers still wait.`}
            </strong>{" "}
            {figures.longest_running_gap_s === null
              ? "The service came back, but the business has not recovered yet."
              : `The longest wait since a service came back is ${span(figures.longest_running_gap_s)}.`}
          </span>
        </p>
      )}
      <Metrics
        items={[
          {
            label: "Affected transactions",
            note: has || data.exposure.length ? "Recovered and pending together" : "No order was recorded, so the impact is unknown",
            icon: PackageX,
            value: counted(figures.orders_affected),
          },
          {
            label: "Recovered",
            note: "Shipment verified",
            icon: CircleCheck,
            value: counted(figures.orders_recovered),
          },
          {
            label: "Pending",
            note: figures.orders_uncertain
              ? `${figures.orders_uncertain} with an unclear outcome`
              : "Still waiting for a shipment",
            icon: Hourglass,
            value: counted(figures.orders_open),
          },
          {
            label: "Financial exposure",
            note: data.exposure.length
              ? `Paid but not shipped. ${amounts(data.exposure, "recovered_minor")} recovered`
              : "No orders were recorded",
            icon: Wallet,
            value: amounts(data.exposure, "amount_minor"),
          },
        ]}
      />
      <Metrics
        items={[
          {
            label: "Highest open severity",
            note: levels.length
              ? levels
                  .map(({ level, count }) => `${count} ${level}`)
                  .join(", ")
              : "No incident is open",
            icon: Siren,
            value: levels.length ? sentence(levels[0].level) : "None",
          },
          {
            label: "Service restoration time",
            note: `Average of ${figures.services_restored} of ${figures.incidents} incidents`,
            icon: Clock,
            value:
              figures.average_service_restoration_s === null
                ? null
                : span(figures.average_service_restoration_s),
          },
          {
            label: "Business recovery time",
            note: `Average of ${figures.businesses_recovered} of ${figures.incidents} incidents`,
            icon: Clock,
            value:
              figures.average_business_recovery_s === null
                ? null
                : span(figures.average_business_recovery_s),
          },
          {
            label: "Recovery gap",
            note: figures.recovery_gaps
              ? `Average wait after the service was healthy, over ${figures.recovery_gaps} finished ${figures.recovery_gaps === 1 ? "incident" : "incidents"}`
              : "No wait has finished yet",
            icon: Hourglass,
            value:
              figures.average_recovery_gap_s === null
                ? null
                : span(figures.average_recovery_gap_s),
          },
        ]}
      />
      {data.items.length ? (
        <Incidents data={data} />
      ) : (
        <Panel title="Incidents">
          <Blank title="No incidents yet">
            Each incident shows up here with the time its service and its
            customers took to recover.
          </Blank>
        </Panel>
      )}
    </>
  );
}

/** Whether customers recovered, beside whether the services did. */
export function BusinessRecovery() {
  const { data, last, error, reload } = usePolled("recovery", EVERY, readAll);
  const { config } = useLive();
  const shown = data ?? last;
  return (
    <>
      <Heading
        title="Business recovery"
        description="A service can be healthy again while paid orders are still stuck. This page keeps the two apart."
      >
        <div className="freshness-line">
          {config?.data_source === "simulated" && (
            <Tag tone="quiet">Practice data</Tag>
          )}
          {shown && (
            <Freshness
              kind={error ? "stale" : "live"}
              at={shown.generated_at}
            />
          )}
          <button className="control" onClick={reload}>
            <RotateCw size={14} aria-hidden="true" /> Refresh
          </button>
        </div>
      </Heading>
      {shown ? (
        <>
          {error && (
            <Problem>
              {error} You’re seeing the last figures received.
            </Problem>
          )}
          <Figures data={shown} />
        </>
      ) : error ? (
        <div className="stack">
          <Problem>{error}</Problem>
          <button className="control" onClick={reload}>
            Try again
          </button>
        </div>
      ) : (
        <div className="loading-view" role="status">
          <span>Adding up the recovery records…</span>
          <div />
          <div />
        </div>
      )}
    </>
  );
}
