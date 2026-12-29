"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  ChevronDown,
  ListTree,
  LoaderCircle,
  Network,
  ScanLine,
} from "lucide-react";
import { Blank, Heading, Panel } from "./common";
import { Purchases } from "@/components/live/purchases";
import { AskBox } from "@/components/live/ask-box";
import { Problem, SignInFirst, StateTag, Tag, Waiting } from "@/components/live/bits";
import { CaseMap, type Mark } from "@/components/live/case-map";
import { CaseSummary } from "@/components/live/case-summary";
import { CodeFixPanel, hasCode } from "@/components/live/code-fix";
import { EvidenceCard, EvidenceChips } from "@/components/live/evidence";
import { FixPanel } from "@/components/live/fix-panel";
import { boxOf, useRepositoryMap } from "@/components/live/repository-map";
import { useAction, useCase, useLive, useSignIn } from "@/components/live/provider";
import { Freshness } from "@/components/live/freshness";
import { DeploymentPreview, IncidentOutcome } from "@/components/live/incident-outcome";
import { gitDraftKey, mappedRepository } from "@/lib/live/git-review";
import { GitReview } from "@/components/live/git-review";
import { ScannedFiles, useMappedSource } from "@/components/live/mapped-source";
import { IncidentTimeline } from "@/components/live/incident-timeline";
import { AutomationPanel } from "@/components/live/autopilot";
import { RelatedIncidents } from "@/components/live/related-incidents";
import { ReviewForm } from "@/components/live/review-form";
import {
  alertTitle,
  caseState,
  edgesNear,
  evidenceIds,
  evidenceKind,
  serviceEdges,
  plainCauses,
  stepLabel,
  stop,
  when,
  type EvidenceKind,
} from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import { dependents } from "@/lib/live/services";
import { connectedEdges, mapEdges } from "@/lib/live/service-map";
import type { Case, Step } from "@/lib/live/types";

const VIEWS = ["Summary", "Evidence", "Map", "Timeline", "Git", "Ask"] as const;
type View = (typeof VIEWS)[number];
const KINDS: [EvidenceKind | "all", string][] = [
  ["all", "All"],
  ["metric", "Numbers"],
  ["trace", "Requests"],
  ["log", "Logs"],
  ["event", "Events"],
  ["change", "Changes"],
  ["code", "Code"],
];

function StartButton({ item }: { item: Case }) {
  const { put } = useLive();
  const { busy, error, run } = useAction();
  const [sure, setSure] = useState(false);
  const fresh = item.status === "new" || item.status === "failed";
  const running = item.status === "investigating";
  const start = () =>
    void run("start", async () => {
      put(await api.investigate(item.id));
      setSure(false);
    });
  return (
    <div className="start">
      {sure && (
        <button className="control" onClick={() => setSure(false)}>
          Keep it
        </button>
      )}
      <button
        className={fresh || sure ? "solid-link" : "control"}
        disabled={running || Boolean(busy)}
        onClick={() => (fresh || sure ? start() : setSure(true))}
      >
        {running || busy ? (
          <LoaderCircle size={16} className="spin" aria-hidden="true" />
        ) : (
          <ScanLine size={16} aria-hidden="true" />
        )}
        {running || busy
          ? "Investigating…"
          : fresh
            ? "Start investigation"
            : sure
              ? "Replace the current findings"
              : "Investigate again"}
      </button>
      <Problem>{error}</Problem>
    </div>
  );
}

function Activity({
  item,
  steps,
  onOpen,
}: {
  item: Case;
  steps: Step[];
  onOpen: (id: string) => void;
}) {
  if (!steps.length)
    return item.status === "investigating" ? (
      <p className="quiet-note" role="status">
        Getting started…
      </p>
    ) : (
      <Blank icon={ListTree} title="No steps yet">
        Each step of the investigation appears here as it happens.
      </Blank>
    );
  return (
    <ol className="steps" aria-live="polite">
      {steps.map((step) => (
        <li key={step.step} data-bad={step.status !== "ok" || undefined}>
          <strong>{stepLabel(step)}</strong>
          {typeof step.args?.service === "string" && (
            <small>{step.args.service}</small>
          )}
          {step.status !== "ok" && <small>This source gave no answer.</small>}
          <EvidenceChips ids={step.exhibits} onOpen={onOpen} />
          <details>
            <summary>What it found</summary>
            <p>{step.summary}</p>
          </details>
        </li>
      ))}
      {item.status === "investigating" && (
        <li className="working">
          <strong>Working…</strong>
        </li>
      )}
    </ol>
  );
}

function Evidence({
  item,
  opened,
  onToggle,
}: {
  item: Case;
  opened: string;
  onToggle: (id: string) => void;
}) {
  const [kind, setKind] = useState<EvidenceKind | "all">("all");
  const ids = evidenceIds(item);
  if (!ids.length)
    return (
      <Blank title="No evidence yet">
        Logs, numbers and requests appear here once they are collected.
      </Blank>
    );
  const kinds = KINDS.filter(
    ([value]) =>
      value === "all" || ids.some((id) => evidenceKind(id) === value),
  );
  // The record someone asked for is always listed, whatever the filter says.
  const shown = ids.filter(
    (id) => kind === "all" || evidenceKind(id) === kind || id === opened,
  );
  return (
    <div className="case-body">
      <div className="choice" role="group" aria-label="Kind of evidence">
        {kinds.map(([value, label]) => (
          <button
            key={value}
            aria-pressed={kind === value}
            onClick={() => setKind(value)}
          >
            {label}
          </button>
        ))}
      </div>
      <ul className="records">
        {shown.map((id) => {
          const step = item.tool_log.find((s) => s.exhibits.includes(id));
          return (
            <li key={id}>
              <button
                aria-expanded={opened === id}
                onClick={() => onToggle(id)}
              >
                <span>{id}</span>
                <small>{step?.summary ?? "Cited as evidence"}</small>
                <ChevronDown size={16} aria-hidden="true" />
              </button>
              {opened === id && <EvidenceCard id={id} step={step} />}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ServiceView({ item }: { item: Case }) {
  const { manifest, compareTraces, config } = useLive();
  useRepositoryMap();
  const box = boxOf(item.service, manifest, config?.repositories);
  const declared = compareTraces || box ? manifest : undefined;
  const cause = item.corrected_cause?.service ?? item.causes[0]?.service;
  const edges = useMemo(
    () => {
      const observed = serviceEdges([item]);
      const roots = box ? [box] : [item.service, cause ?? ""];
      return process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1"
        ? connectedEdges(mapEdges(box ? [] : observed, declared), roots)
        : edgesNear(observed, roots);
    },
    [item, cause, declared, box],
  );
  const marks = useMemo(() => {
    if (box) {
      const reach = Object.fromEntries(dependents(edges, box).map((name) => [name, "alert" as Mark]));
      return { ...reach, [box]: "cause" as Mark };
    }
    const found: Record<string, Mark> = { [item.service]: "alert" };
    if (cause && item.status !== "rejected") found[cause] = "cause";
    return found;
  }, [item.service, item.status, cause, box, edges]);
  if (!edges.length)
    return (
      <Blank icon={Network} title="No map yet">
        The map is drawn from the service calls the investigation sees.
      </Blank>
    );
  return (
    <div className="case-body">
      <p className="map-key">
        <span className="map-alert">{box ? "Can be affected" : "Raised the alert"}</span>
        <span className="map-cause">
          {item.status === "confirmed" ? "Cause" : "Likely cause"}
        </span>
        An arrow means “calls”.
      </p>
      {box && declared && <p className="quiet-note">
        {item.service} is part of “{declared.services.find((entry) => entry.id === box)?.label}” in {config?.repositories?.[item.service]}.
        Its connections were found in the repository files.
      </p>}
      {declared && !box && <p className="quiet-note">
        {declared.environment} · Dashed connections come from the imported map.
      </p>}
      <CaseMap edges={edges} marks={marks} describe={declared ? (id) => {
        const service = declared.services.find((entry) => entry.id === id);
        return service ? <>
          <strong>{service.label}</strong>
          <code>{id}</code>
          <span>{service.kind} · {service.provider}</span>
        </> : id;
      } : undefined} />
      <p className="quiet-note">
        {process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1"
          ? "Showing connected services in this incident."
          : "Only the services next to the problem are shown."}{" "}
        <Link className="text-link" href="/services">
          See all services
        </Link>
      </p>
    </div>
  );
}

function Timeline({
  item,
  onOpen,
}: {
  item: Case;
  onOpen: (id: string) => void;
}) {
  const entries = [...item.timeline].sort(
    (a, b) => (Date.parse(a.time) || 0) - (Date.parse(b.time) || 0),
  );
  return (
    <ol className="steps">
      {entries.map((entry, index) => (
        <li key={index}>
          <small>{when(entry.time)} UTC</small>
          <p>{plainCauses(entry.text)}</p>
          <EvidenceChips ids={entry.exhibits} onOpen={onOpen} />
        </li>
      ))}
    </ol>
  );
}

export function Investigation({ id }: { id: string }) {
  const { cases, link, config, manifest, compareTraces } = useLive();
  const { item, steps, missing, problem } = useCase(id);
  const { reviewer } = useSignIn();
  const v2 = process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1";
  const [view, setView] = useState<View>("Summary");
  const [pane, setPane] = useState("Case");
  const [opened, setOpened] = useState("");
  const source = useMappedSource(v2 && item && !missing && !problem && !hasCode(item) &&
    item.status !== "investigating" && item.status !== "new" ? item : undefined);
  if (link === "signed-out" || problem?.status === 401)
    return <SignInFirst>Sign in to view this incident.</SignInFirst>;
  if (problem?.status === 403)
    return <Problem>{problem.message}</Problem>;
  if (!item || missing)
    return (
      <>
        <Heading title="Incident" description={id} />
        <Panel title="Case">
          {problem && !missing ? (
            <Problem>{problem.message}</Problem>
          ) : missing || (cases && link === "online") ? (
            <Blank title="No incident with this number">
              Check the incident number or search by service name.{" "}
              <Link href="/incidents">See all incidents</Link>
            </Blank>
          ) : (
            <Waiting title="Loading">Loading this incident.</Waiting>
          )}
        </Panel>
      </>
    );
  const draftKey = reviewer && gitDraftKey(reviewer.name, item.id);
  const openGit = () => {
    setView("Git");
    setPane("Case");
  };
  const show = (evidence: string) => {
    setOpened(evidence);
    setView("Evidence");
    setPane("Case");
  };
  return (
    <>
      <Heading
        title={alertTitle(item.alert_name)}
        description={`${stop(item.summary)} Opened ${when(item.firing_time)} UTC.`}
      >
        {!v2 && <StartButton key={item.id} item={item} />}
      </Heading>
      {v2 && problem && <Problem>{problem.message} Showing the last incident received.</Problem>}
      {v2 && <IncidentOutcome key={item.id} item={item} />}
      {item.alert_name === "CheckoutShipmentRejected" && (
        <Panel title="Customer recovery"><Purchases incident={item.id}/></Panel>
      )}
      <div className="case-line">
        <StateTag item={item} />
        <span className="severity" data-level={item.severity}>
          {item.severity}
        </span>
        <code>{item.id}</code>
        {item.data_source === "simulated" && (
          <Tag tone="quiet">Practice data</Tag>
        )}
        {link === "offline" || problem ? (
          <Freshness kind="stale">Not connected</Freshness>
        ) : item.alert_name === "CheckoutShipmentRejected" ? null : // This API doesn't follow a refused order's recovery. Its timeline says if it is over.
        v2 || caseState(item).open ? (
          <Freshness kind="live">Updates by itself</Freshness>
        ) : (
          <Freshness kind="history">This incident is closed</Freshness>
        )}
        <Link
          className="text-link"
          href={`/fault-dna?incident=${encodeURIComponent(id)}`}
        >
          Possible causes <ArrowUpRight size={14} />
        </Link>
      </div>
      <div className="mobile-panes view-tabs" aria-label="Case panels">
        {["Steps", "Case", "Decide"].map((label) => (
          <button
            key={label}
            aria-pressed={pane === label}
            onClick={() => setPane(label)}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="case-grid" data-pane={pane}>
        <section className="work-panel">
          <div className="panel-head">
            <h2>What Exhibit did</h2>
            {item.status === "investigating" && <Tag tone="busy">Live</Tag>}
          </div>
          <Activity item={item} steps={steps} onOpen={show} />
        </section>
        <section className="work-panel">
          <div className="view-tabs" aria-label="Case views">
            {VIEWS.filter((tab) => v2 || tab !== "Git").map((tab) => (
              <button
                key={tab}
                aria-pressed={view === tab}
                onClick={() => setView(tab)}
              >
                {tab}
              </button>
            ))}
          </div>
          {view === "Summary" && <CaseSummary item={item} onOpen={show} />}
          {view === "Evidence" && (
            <Evidence
              item={item}
              opened={opened}
              onToggle={(next) => setOpened(next === opened ? "" : next)}
            />
          )}
          {view === "Map" && <ServiceView item={item} />}
          {v2 && view === "Git" && (
            <>
              {item.service === "customworks-header-lab" && <div className="case-body">
                <h3>Practice client change</h3>
                <p>Only the isolated caller changes. The linked CustomWorks source below stays read-only.</p>
                {item.code_fix ? <pre className="command">{item.code_fix.diff}</pre> :
                  <p>Accept the supported cause and run the dry run to generate the configuration diff.</p>}
              </div>}
              {source.data && <ScannedFiles source={source.data} />}
              {source.loading && <p role="status" className="case-body">Reading the connected GitHub source…</p>}
              {source.error && <div className="case-body">
                <Problem>{source.error}</Problem>
                <button className="control" onClick={source.retry}>Retry source lookup</button>
              </div>}
              {evidenceIds(item)
                .filter((id) => evidenceKind(id) === "code")
                .map((id) => (
                  <div className="case-body" key={id}>
                    <EvidenceCard id={id} />
                  </div>
                ))}
              {draftKey && <GitReview key={draftKey} draftKey={draftKey} service={item.service}
                defaultRevision={item.source_ref?.revision ?? source.ref?.revision}
                defaultRepository={item.source_ref?.repository ?? source.ref?.repository ?? mappedRepository(item.service, config?.repositories,
                  manifest?.github || compareTraces ? manifest?.services : undefined)} />}
            </>
          )}
          {view === "Timeline" && (
            <div className="case-body">
              <section>
                <h2>From failure to recovery</h2>
                <IncidentTimeline key={item.id} id={item.id} />
              </section>
              <section>
                <h2>Investigation notes and their evidence</h2>
                <Timeline item={item} onOpen={show} />
              </section>
            </div>
          )}
          {view === "Ask" && (
            <div className="case-body">
              <AskBox item={item} onOpen={show} />
            </div>
          )}
        </section>
        <section className="case-side">
          {!v2 && <AutomationPanel item={item} />}
          <Panel title="Is this the cause?">
            <div className="panel-copy">
              {v2 && (link !== "online" || problem) ? (
                <p className="quiet-note">Reconnect before reviewing this diagnosis.</p>
              ) : v2 && reviewer && !reviewer.roles.includes("reviewer") ? (
                <p className="quiet-note">A reviewer must record this decision.</p>
              ) : (
                <ReviewForm
                  key={`${item.id}:${item.causes[0]?.service}:${item.causes[0]?.summary}`}
                  item={item}
                />
              )}
            </div>
          </Panel>
          <Panel title={v2 ? "Proposed change" : "Suggested fix"}>
            <div className="panel-copy">
              {v2 ? (
                <DeploymentPreview item={item} onOpenGit={openGit} source={source} />
              ) : (
                <FixPanel key={item.proposed_action?.id ?? "none"} item={item} />
              )}
              <CodeFixPanel key={JSON.stringify([reviewer?.name, item.id])} item={item} deploymentReview={v2}
                onReviewEvidence={() => show("")} />
            </div>
          </Panel>
          {!v2 && <RelatedIncidents key={item.id} item={item} onOpen={show} />}
        </section>
      </div>
    </>
  );
}
