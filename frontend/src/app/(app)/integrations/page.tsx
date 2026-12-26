import {
  Activity,
  BellRing,
  Binary,
  Boxes,
  FileClock,
  ListTree,
  Microscope,
  ScanLine,
} from "lucide-react";
import { Heading, OfflineBadge } from "@/components/workspace/common";
const sources = [
  {
    name: "Prometheus",
    type: "Metrics",
    icon: Activity,
    description:
      "Time-windowed service measurements and threshold observations.",
  },
  {
    name: "Jaeger",
    type: "Traces",
    icon: ListTree,
    description: "Parent and child spans for observed service calls.",
  },
  {
    name: "Loki",
    type: "Logs",
    icon: FileClock,
    description: "Time-scoped, redacted log excerpts for incident evidence.",
  },
  {
    name: "Kubernetes",
    type: "Infrastructure",
    icon: Boxes,
    description: "Deployment changes, readiness and restart observations.",
  },
  {
    name: "Alertmanager",
    type: "Alert intake",
    icon: BellRing,
    description: "Incoming alert notifications that open incident cases.",
  },
  {
    name: "Order journal",
    type: "Transactions",
    icon: Binary,
    description: "Order receipts, dispatch events and shipping references.",
  },
  {
    name: "Gemini",
    type: "Investigation model",
    icon: ScanLine,
    description:
      "Model availability and measured usage from the investigation service.",
  },
  {
    name: "Lab adapter",
    type: "Experiments",
    icon: Microscope,
    description:
      "Scoped observations and verification from the lab environment.",
  },
];
export default function IntegrationsPage() {
  return (
    <>
      <Heading
        title="Integrations"
        description="Inspect source coverage, connection status, and the last successful sample."
      >
        <button disabled className="control">
          Test connections
        </button>
      </Heading>
      <div className="source-grid">
        {sources.map(({ name, type, icon: Icon, description }) => (
          <details className="source-card" key={name}>
            <summary>
              <span className="source-icon">
                <Icon size={21} />
              </span>
              <span>
                <strong>{name}</strong>
                <small>{type}</small>
              </span>
              <span className="expand-sign" aria-hidden="true">
                +
              </span>
            </summary>
            <p>{description}</p>
            <dl>
              <dt>Connection</dt>
              <dd>Unchecked</dd>
              <dt>Last sample</dt>
              <dd>Unavailable</dd>
            </dl>
            <button disabled className="control">
              Configure
            </button>
          </details>
        ))}
      </div>
      <OfflineBadge />
    </>
  );
}
