"use client";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CircuitBoard,
  Hand,
  RadioTower,
  Sparkles,
} from "lucide-react";
import { CaseTable, LinkBadge, Waiting } from "@/components/live/bits";
import { useLive } from "@/components/live/provider";
import { NewAlert } from "@/components/live/new-alert";
import { MoneyAtRisk, SourceFreshness } from "@/components/live/overview-extra";
import { ParticleEye } from "@/components/shared/particle-eye";
import { Metrics, Panel } from "@/components/workspace/common";
import {
  alertTitle,
  caseState,
  causeLabel,
  failedRequests,
  needsPerson,
} from "@/lib/live/cases";

export default function OverviewPage() {
  const { cases } = useLive();
  const open = cases?.filter((item) => caseState(item).open) ?? [];
  const mine = open.filter(needsPerson);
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
  return (
    <>
      <section className="report-studio">
        <div className="report-intro">
          <ParticleEye className="report-eye" lid="#4a4038" accent="#ff3b00" />
          <LinkBadge />
          <h1>
            What went <br />
            wrong<span>?</span>
          </h1>
          <p>
            Describe what people saw and where it happened. Exhibit checks
            available records for clues. You decide whether the cause fits and
            whether to run a fix.
          </p>
          <Link className="text-link" href="/integrations">
            See what data Exhibit can check <ArrowRight size={15} />
          </Link>
        </div>
        <NewAlert />
      </section>
      <Metrics
        items={[
          {
            label: "Open incidents",
            note: "Problems still being tracked",
            icon: RadioTower,
            value: cases && open.length,
          },
          {
            label: "Waiting for you",
            note: "Check a cause or a fix",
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
            note: "Last measured across open cases",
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
          <h2>What to review next</h2>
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
        </section>
        <SourceFreshness />
        <MoneyAtRisk />
      </div>
    </>
  );
}
