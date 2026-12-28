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
import { request } from "@/lib/live/client";
import { formatUtcTimestamp } from "@/lib/format";
import { Heading, Panel } from "@/components/workspace/common";
import {
  SOURCES,
  sourceStatus,
  when,
  type SourceName,
  type Tone,
} from "@/lib/live/cases";

type Snapshot = {
  source: string;
  sampled_at: string;
  stale: boolean;
  services: {
    service: string;
    requests_per_second: number | null;
    error_percent: number | null;
    p95_ms: number | null;
    unavailable?: boolean;
  }[];
};

function ServiceMetrics() {
  const { reviewer } = useSignIn();
  const { data, error, reload } = useLoad(reviewer?.name ?? null, () =>
    request<{ sources: Snapshot[] }>("/api/v2/service-snapshots"),
  );
  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(reload, 30_000);
    return () => clearInterval(timer);
  }, [reviewer, reload]);
  if (!reviewer) return null;
  const value = (n: number | null) => n == null ? "—" : n.toFixed(2);
  return (
    <Panel title="Connected services">
      <Problem>{error}</Problem>
      {data?.sources.length === 0 && <p>No service metrics received yet.</p>}
      {data?.sources.map((report) => (
        <section key={report.source}>
          <h3>{report.source} · {formatUtcTimestamp(report.sampled_at)}</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th>Service</th><th>Sample</th><th>Requests/s</th><th>Errors (%)</th><th>p95 (ms)</th></tr>
              </thead>
              <tbody>
                {report.services.map((row) => (
                  <tr key={row.service}>
                    <td>{row.service}</td>
                    <td>{report.stale ? "Stale" : row.unavailable ? "Unavailable" :
                      row.requests_per_second == null ? "No data" : row.requests_per_second === 0 ? "No traffic" : "Current"}</td>
                    <td>{value(row.requests_per_second)}</td>
                    <td>{value(row.error_percent)}</td>
                    <td>{value(row.p95_ms)}</td>
                  </tr>
                ))}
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
  const models = config?.offline_demo
    ? config.models
    : Object.values(config?.ai_providers ?? {}).flat();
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
      state: !online ? "Not known" : config.offline_demo ? "Local rules" :
        models.length ? "Configured" : "Missing key",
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
