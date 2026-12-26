"use client";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  CircuitBoard,
  Hand,
  RadioTower,
  ScanLine,
  Sparkles,
} from "lucide-react";
import { CaseTable, LinkBadge, Waiting } from "@/components/live/bits";
import { useLive } from "@/components/live/provider";
import { Heading, Metrics, Panel } from "@/components/workspace/common";
import {
  alertTitle,
  caseState,
  causeLabel,
  failedRequests,
} from "@/lib/live/cases";

export default function OverviewPage() {
  const { cases, link } = useLive();
  const open = cases?.filter((item) => caseState(item).open) ?? [];
  const mine = open.filter((item) => caseState(item).tone === "act");
  const services = new Set(
    open.flatMap((item) => [
      item.service,
      ...(item.impact?.services ?? [])
        .filter((service) => service.status === "failing")
        .map((service) => service.service),
    ]),
  );
  const counted = open.map(failedRequests).filter((count) => count !== null);
  const failed = counted.reduce((sum, count) => sum + count, 0);
  const next =
    mine.find((item) => item.causes.length) ?? mine[0] ?? open[0] ?? null;
  const headline = !cases
    ? link === "offline"
      ? "No signal"
      : "Connecting"
    : open.length === 0
      ? "All quiet"
      : `${open.length} ${open.length === 1 ? "incident" : "incidents"} open`;
  return (
    <>
      <Heading
        title="Overview"
        description="What is broken, what is waiting for you and what to do next."
      >
        <Link className="solid-link" href="/incidents">
          <ScanLine size={16} /> See incidents
        </Link>
      </Heading>
      <section className="signal-panel">
        <div className="signal-copy">
          <div className="signal-caption">
            <Activity size={17} /> Right now
          </div>
          <h2>
            {headline}
            <span>.</span>
          </h2>
          <p>
            {!cases
              ? link === "offline"
                ? "The backend is not answering. This page keeps trying."
                : "Asking the backend for the latest incidents."
              : open.length === 0
                ? "Nothing needs attention. New alerts appear here by themselves."
                : mine.length
                  ? `${mine.length} ${mine.length === 1 ? "is" : "are"} waiting for a person to decide.`
                  : "None of them is waiting for a decision yet."}
          </p>
          <Link href={next ? `/incidents/${next.id}` : "/services"}>
            {next ? "Open the next one" : "See the services"}{" "}
            <ArrowUpRight size={15} />
          </Link>
        </div>
        <div aria-hidden="true" className="signal-art">
          <div className="signal-orbits" />
          <span className="crosshair cross-a">+</span>
          <span className="crosshair cross-b">+</span>
        </div>
      </section>
      <Metrics
        items={[
          {
            label: "Open incidents",
            note: "Not fixed or closed yet",
            icon: RadioTower,
            value: cases && open.length,
          },
          {
            label: "Waiting for you",
            note: "A cause or a fix to decide on",
            icon: Hand,
            value: cases && mine.length,
          },
          {
            label: "Services affected",
            note: "In open incidents",
            icon: CircuitBoard,
            value: cases && services.size,
          },
          {
            label: "Failed requests",
            note: "In open incidents, as last counted",
            icon: Activity,
            value:
              cases && (counted.length || !open.length)
                ? failed.toLocaleString("en-GB")
                : null,
          },
        ]}
      />
      <div className="overview-lower">
        <Panel
          title="Latest incidents"
          action={
            <Link className="text-link" href="/incidents">
              View all <ArrowRight size={14} />
            </Link>
          }
        >
          {cases?.length ? (
            <CaseTable
              cases={cases.slice(0, 6)}
              columns={["case", "state", "service", "opened"]}
            />
          ) : (
            <Waiting title="No incidents yet">
              New alerts show up here by themselves.
            </Waiting>
          )}
        </Panel>
        <section className="insight-panel">
          <div className="insight-icon">
            <Sparkles size={20} />
          </div>
          <h2>Next up</h2>
          {next ? (
            <>
              <p>
                <strong>{alertTitle(next.alert_name)}</strong>
              </p>
              <p>
                {next.causes[0]
                  ? `Likely cause: ${next.causes[0].service}, ${causeLabel(next.causes[0].cause_type).toLowerCase()}.`
                  : next.summary}
              </p>
              <Link className="text-link" href={`/incidents/${next.id}`}>
                {caseState(next).label} <ArrowRight size={14} />
              </Link>
            </>
          ) : (
            <p>
              {cases
                ? "Nothing is waiting for you."
                : "The most urgent incident appears here."}
            </p>
          )}
          <LinkBadge />
        </section>
      </div>
    </>
  );
}
