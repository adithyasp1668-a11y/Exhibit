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
import { useLedger } from "@/components/live/purchases";
import { Heading } from "@/components/workspace/common";
import {
  SOURCES,
  sourceStatus,
  when,
  type SourceName,
  type Tone,
} from "@/lib/live/cases";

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
