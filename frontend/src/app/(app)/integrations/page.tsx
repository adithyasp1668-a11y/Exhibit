"use client";
import { useEffect } from "react";
import {
  Activity,
  BellRing,
  Binary,
  Boxes,
  FileClock,
  GitBranch,
  ListTree,
  ScanLine,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { ApiKeysPanel } from "@/components/live/api-keys";
import { LinkBadge, Problem, Tag } from "@/components/live/bits";
import { useAction, useLive, useLoad, useSignIn } from "@/components/live/provider";
import { useLedger } from "@/components/live/purchases";
import { formatUtcTimestamp } from "@/lib/format";
import { v2Api } from "@/lib/v2/client";
import {
  formatMetricValue,
  isSyntheticProbe,
  snapshotAgeLabel,
  snapshotStatus,
} from "@/lib/v2/helpers";
import type { V2ServiceSnapshot } from "@/lib/v2/types";
import { Heading, Panel } from "@/components/workspace/common";
import {
  SOURCES,
  sourceStatus,
  when,
  type SourceName,
  type Tone,
} from "@/lib/live/cases";

function ServiceMetrics() {
  const { reviewer } = useSignIn();
  const { data, last, error, loading, reload } = useLoad(
    reviewer?.name ?? null,
    () => v2Api.serviceSnapshots(),
  );
  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(reload, 30_000);
    return () => clearInterval(timer);
  }, [reviewer, reload]);
  if (!reviewer) return null;
  const shown = data ?? last;
  const sources: V2ServiceSnapshot[] = shown?.sources ?? [];
  return (
    <Panel
      title="Connected services (V2 snapshots)"
      action={
        <button className="control" disabled={loading} onClick={reload}>
          {loading ? "Checking…" : "Refresh snapshots"}
        </button>
      }
    >
      <Problem>
        {error && shown
          ? `${error} Showing the last received service snapshot.`
          : error}
      </Problem>
      {!shown && loading && (
        <p className="quiet-note" role="status">
          Loading connected service snapshots…
        </p>
      )}
      {shown && sources.length === 0 && (
        <p className="quiet-note">
          No service metrics received yet. Connected sources (for example,
          CustomWorks catalogue probes) appear here once they report to{" "}
          <code>/api/v2/service-snapshots</code>.
        </p>
      )}
      {sources.map((report) => (
        <section key={report.source} className="stack" style={{ padding: "14px 20px" }}>
          <div className="start">
            <h3>{report.source}</h3>
            {report.environment && <Tag tone="quiet">env: {report.environment}</Tag>}
            <Tag tone={report.stale ? "wait" : "good"}>
              {report.stale ? "Stale (>90s)" : "Fresh"}
            </Tag>
            <span className="quiet-note">
              Sampled {formatUtcTimestamp(report.sampled_at)} (
              {snapshotAgeLabel(report.sampled_at)})
              {report.received_at
                ? ` · received ${formatUtcTimestamp(report.received_at)}`
                : ""}
            </span>
          </div>
          <div className="table-scroll" style={{ width: "100%" }}>
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Status</th>
                  <th>Requests/s</th>
                  <th>Errors (%)</th>
                  <th>p95 (ms)</th>
                </tr>
              </thead>
              <tbody>
                {report.services.map((row) => {
                  const status = snapshotStatus(report, row);
                  const synthetic = isSyntheticProbe(row.service);
                  const reading = report.observations?.find((item) => item.service === row.service);
                  return (
                    <tr key={row.service}>
                      <td>
                        <strong>{row.service}</strong>
                        {reading && (
                          <p className="quiet-note">
                            {reading.kind === "request" ? "Last repeated check (not customer traffic)" : "Last reading"}
                            : {reading.summary}, {formatUtcTimestamp(reading.observed_at)}
                            {reading.stale ? " · out of date" : ""}
                          </p>
                        )}
                        {synthetic && (
                          <p className="quiet-note">
                            Synthetic probe — does not measure live user throughput.
                          </p>
                        )}
                      </td>
                      <td>
                        <Tag tone={status.tone}>{status.label}</Tag>
                        <p className="quiet-note">{status.detail}</p>
                      </td>
                      <td>{formatMetricValue(row.requests_per_second)}</td>
                      <td>{formatMetricValue(row.error_percent)}</td>
                      <td>{formatMetricValue(row.p95_ms)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </Panel>
  );
}

const ABOUT: Record<SourceName, { icon: LucideIcon; description: string }> = {
  Prometheus: {
    icon: Activity,
    description: "How fast, how busy and how healthy each service is.",
  },
  Jaeger: {
    icon: ListTree,
    description: "The path of a request through every service it touched.",
  },
  Loki: {
    icon: FileClock,
    description: "What each service wrote down while it was failing.",
  },
  Kubernetes: {
    icon: Boxes,
    description: "Restarts, new versions and changed settings.",
  },
};

/** The ledger only opens for a signed-in reviewer, so say when we can't tell. */
function ordersState({ data, error, reviewer }: ReturnType<typeof useLedger>): {
  tone: Tone;
  state: string;
  seen: string;
} {
  if (!reviewer) return { tone: "quiet", state: "Sign in to check", seen: "" };
  if (error) return { tone: "bad", state: "No answer", seen: "" };
  if (!data) return { tone: "quiet", state: "Checking", seen: "" };
  const times = data.items.flatMap((order) =>
    order.steps.map((step) => Date.parse(step.observed_at)),
  );
  return times.length
    ? {
        tone: "good",
        state: "Receiving orders",
        seen: `Newest order event ${when(new Date(Math.max(...times)).toISOString())} UTC`,
      }
    : { tone: "quiet", state: "Connected, no orders yet", seen: "" };
}

export default function IntegrationsPage() {
  const { cases, config, link, refresh } = useLive();
  const { busy, run } = useAction();
  const ledger = useLedger();
  const cards: {
    name: string;
    type: string;
    icon: LucideIcon;
    description: string;
    tone: Tone;
    state: string;
    seen: string;
  }[] = SOURCES.map(({ name, type }) => {
    const { state, answered } = sourceStatus(cases ?? [], name);
    return {
      name,
      type,
      ...ABOUT[name],
      ...{
        answered: { tone: "good" as const, state: "Answered" },
        silent: { tone: "bad" as const, state: "No answer" },
        unused: { tone: "quiet" as const, state: "Not used yet" },
      }[state],
      seen: answered
        ? `Last answered for the ${when(answered.firing_time)} UTC incident`
        : "",
    };
  });
  const online = link === "online" && config;
  const models = Object.values(config?.ai_providers ?? {}).flat();
  const byAlert = cases?.find((item) => !item.submitted_by);
  cards.push(
    {
      name: "Alertmanager",
      type: "Alerts",
      icon: BellRing,
      description: "Sends an alert here, which opens an incident by itself.",
      tone: byAlert ? "good" : "quiet",
      state: byAlert ? "Has sent alerts" : "No alerts yet",
      seen: byAlert ? `Last alert ${when(byAlert.firing_time)} UTC` : "",
    },
    {
      name: "AI model",
      type: online && models.length ? models.join(", ") : "Investigator",
      icon: ScanLine,
      description: online
        ? `Reads the evidence and suggests a cause. ${models.length ? "Default: " + config.models[0] + "." : "No API key configured."}`
        : "Reads the evidence and suggests a cause.",
      tone: online && models.length ? "good" : "quiet",
      state: !online ? "Not known" : models.length ? "Configured" : "Missing key",
      seen: "",
    },
    {
      name: "Reviewers",
      type: "People",
      icon: UserRound,
      description: "Only a signed-in reviewer can accept a cause or run a fix.",
      tone: online ? (config.reviewers_configured ? "good" : "bad") : "quiet",
      state: online
        ? config.reviewers_configured
          ? "Set up"
          : "Nobody set up"
        : "Not known",
      seen: "",
    },
    {
      name: "Order records",
      type: "Orders and payments",
      icon: Binary,
      description: "Each order’s payment and shipping steps, matched together.",
      ...ordersState(ledger),
    },
  );
  if (process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1") {
    cards.push({
      name: "GitHub",
      type: "Source code",
      icon: GitBranch,
      description: "Scan repositories configured for this workspace from the Services page. Use an incident’s Git tab to inspect a commit or local patch.",
      tone: "quiet",
      state: "Workspace configuration required",
      seen: "",
    });
  }
  return (
    <>
      <Heading
        title="Data sources"
        description="Logs record events, metrics track numbers and traces show how a request moved through the app. Check which sources responded."
      >
        <button
          className="control"
          disabled={Boolean(busy)}
          onClick={() => {
            ledger.reload();
            void run("check", refresh);
          }}
        >
          {busy ? "Checking…" : "Check again"}
        </button>
      </Heading>
      {link === "offline" && (
        <Problem>Can’t connect to Exhibit. We’ll retry automatically.</Problem>
      )}
      <LinkBadge />
      {process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1" && (
        <>
          <ApiKeysPanel />
          <ServiceMetrics />
        </>
      )}
      <div className="source-grid">
        {cards.map(
          ({ name, type, icon: Icon, description, tone, state, seen }) => (
            <article className="source-card" key={name}>
              <header>
                <span className="source-icon">
                  <Icon size={21} />
                </span>
                <span>
                  <strong>{name}</strong>
                  <small>{type}</small>
                </span>
              </header>
              <p>{description}</p>
              <Tag tone={tone}>{state}</Tag>
              {seen && <small>{seen}</small>}
            </article>
          ),
        )}
      </div>
    </>
  );
}
