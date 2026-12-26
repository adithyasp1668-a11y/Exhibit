"use client";
import { useState } from "react";
import { Activity, Clock, Gauge } from "lucide-react";
import { EmptyTable, Heading, Metrics, Panel } from "./common";
export function Reports({ evaluation = false }: { evaluation?: boolean }) {
  const [bench, setBench] = useState(evaluation);
  return (
    <>
      <Heading
        title="Reports"
        description="Review incident trends, service reliability, and measured investigation performance."
      >
        <select aria-label="Reporting period" defaultValue="Last 30 days">
          {["Last 7 days", "Last 30 days", "Last 90 days"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </Heading>
      <Metrics
        items={[
          {
            label: "Mean time to resolution",
            note: "Resolved cases only",
            icon: Clock,
          },
          {
            label: "Service reliability",
            note: "Requires observation coverage",
            icon: Activity,
          },
          {
            label: "Investigation duration",
            note: "Completed investigations",
            icon: Gauge,
          },
        ]}
      />
      <Panel title="Performance history">
        <div className="view-tabs">
          <button aria-pressed={!bench} onClick={() => setBench(false)}>
            Incident trends
          </button>
          <button aria-pressed={bench} onClick={() => setBench(true)}>
            AI benchmarks
          </button>
        </div>
        <EmptyTable
          columns={
            bench
              ? ["Attempt", "Model", "Result", "Latency", "Usage"]
              : ["Period", "Opened", "Resolved", "Mean resolution time"]
          }
          title={
            bench
              ? "Measured comparisons unavailable"
              : "Lifecycle records unavailable"
          }
          description={
            bench
              ? "Comparable runs include misses, abstentions and usage alongside successful diagnoses."
              : "Trends require dated incident and resolution records for the selected period."
          }
        />
      </Panel>
    </>
  );
}
