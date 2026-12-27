"use client";
import {
  Activity,
  BellRing,
  Binary,
  Boxes,
  FileClock,
  ListTree,
  ScanLine,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { LinkBadge, Problem, Tag } from "@/components/live/bits";
import { useAction, useLive } from "@/components/live/provider";
import { Heading } from "@/components/workspace/common";
import { when, type Tone } from "@/lib/live/cases";

/** Each source is judged by the last investigation step that asked it something. */
const SOURCES: {
  name: string;
  type: string;
  icon: LucideIcon;
  tools: string[];
  description: string;
}[] = [
  {
    name: "Prometheus",
    type: "Numbers",
    icon: Activity,
    tools: ["get_metrics"],
    description: "How fast, how busy and how healthy each service is.",
  },
  {
    name: "Jaeger",
    type: "Requests",
    icon: ListTree,
    tools: ["get_traces", "get_service_graph"],
    description: "The path of a request through every service it touched.",
  },
  {
    name: "Loki",
    type: "Logs",
    icon: FileClock,
    tools: ["get_logs"],
    description: "What each service wrote down while it was failing.",
  },
  {
    name: "Kubernetes",
    type: "Cluster",
    icon: Boxes,
    tools: ["get_k8s_events", "get_recent_changes"],
    description: "Restarts, new versions and changed settings.",
  },
];

export default function IntegrationsPage() {
  const { cases, config, link, refresh } = useLive();
  const { busy, run } = useAction();
  const cards: {
    name: string;
    type: string;
    icon: LucideIcon;
    description: string;
    tone: Tone;
    state: string;
    seen: string;
  }[] = SOURCES.map(({ tools, ...source }) => {
    const item = cases?.find((other) =>
      other.tool_log.some((step) => tools.includes(step.tool)),
    );
    const step = item?.tool_log.findLast((s) => tools.includes(s.tool));
    return {
      ...source,
      tone: !step ? "quiet" : step.status === "ok" ? "good" : "bad",
      state: !step
        ? "Not used yet"
        : step.status === "ok"
          ? "Answered"
          : "No answer",
      seen: item ? when(item.firing_time) : "—",
    };
  });
  const online = link === "online" && config;
  const byAlert = cases?.find((item) => !item.submitted_by);
  cards.push(
    {
      name: "Alertmanager",
      type: "Alerts",
      icon: BellRing,
      description: "Sends an alert here, which opens an incident by itself.",
      tone: byAlert ? "good" : "quiet",
      state: byAlert ? "Has sent alerts" : "No alerts yet",
      seen: byAlert ? when(byAlert.firing_time) : "—",
    },
    {
      name: "AI model",
      type: online ? config.models[0] : "Investigator",
      icon: ScanLine,
      description: online
        ? `Reads the evidence and suggests a cause. Set up: ${config.models.join(", ")}.`
        : "Reads the evidence and suggests a cause.",
      tone: online && config.models.length ? "good" : "quiet",
      state: online && config.models.length ? "Set up" : "Not known",
      seen: "—",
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
      seen: "—",
    },
    {
      name: "Order records",
      type: "Orders and payments",
      icon: Binary,
      description: "Matching orders to payments is planned, but not built yet.",
      tone: "quiet",
      state: "Not built yet",
      seen: "—",
    },
  );
  return (
    <>
      <Heading
        title="Data sources"
        description="Logs record events, metrics track numbers and traces show how a request moved through the app. Check which sources responded."
      >
        <button
          className="control"
          disabled={Boolean(busy)}
          onClick={() => void run("check", refresh)}
        >
          {busy ? "Checking…" : "Check again"}
        </button>
      </Heading>
      {link === "offline" && (
        <Problem>Can’t connect to Exibit. We’ll retry automatically.</Problem>
      )}
      <LinkBadge />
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
              {seen !== "—" && <small>Last used {seen} UTC</small>}
            </article>
          ),
        )}
      </div>
    </>
  );
}
