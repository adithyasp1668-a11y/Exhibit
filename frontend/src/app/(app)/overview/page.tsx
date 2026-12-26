import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  CircuitBoard,
  CreditCard,
  RadioTower,
  ScanLine,
  Sparkles,
} from "lucide-react";
import {
  EmptyTable,
  Heading,
  Metrics,
  OfflineBadge,
  Panel,
} from "@/components/workspace/common";

export default function OverviewPage() {
  return (
    <>
      <Heading
        title="Overview"
        description="Infrastructure health, incident activity, and investigation priorities."
      >
        <Link className="solid-link" href="/investigations">
          <ScanLine size={16} /> Open investigations
        </Link>
      </Heading>
      <section className="signal-panel">
        <div className="signal-copy">
          <div className="signal-caption">
            <Activity size={17} /> Infrastructure health
          </div>
          <h2>
            Awaiting signal<span>.</span>
          </h2>
          <p>
            Connect a telemetry source to see the health of your infrastructure.
          </p>
          <Link href="/integrations">
            View integrations <ArrowUpRight size={15} />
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
            label: "Active incidents",
            note: "Open and investigating",
            icon: RadioTower,
          },
          {
            label: "Online services",
            note: "Last reported healthy",
            icon: CircuitBoard,
          },
          {
            label: "Affected services",
            note: "Linked to an incident",
            icon: Activity,
          },
          {
            label: "Open exposure",
            note: "Tracked by currency",
            icon: CreditCard,
          },
        ]}
      />
      <div className="overview-lower">
        <Panel
          title="Recent incidents"
          action={
            <Link className="text-link" href="/incidents">
              View all <ArrowRight size={14} />
            </Link>
          }
        >
          <EmptyTable
            columns={["Incident", "Severity", "Service", "Opened"]}
            title="Incident feed is offline"
            description="Recent incidents appear here when the workspace is connected."
          />
        </Panel>
        <section className="insight-panel">
          <div className="insight-icon">
            <Sparkles size={20} />
          </div>
          <h2>Priority insight</h2>
          <p>
            A finding backed by incident evidence will appear after an
            investigation.
          </p>
          <OfflineBadge />
          <Link className="text-link" href="/fault-dna">
            Explore Fault DNA <ArrowRight size={14} />
          </Link>
        </section>
      </div>
    </>
  );
}
