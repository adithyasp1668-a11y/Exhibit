"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, ListTree, ScanLine } from "lucide-react";
import { Blank, Heading, OfflineBadge, Panel } from "./common";

import { ObservedTrace } from "@/components/graph/observed-trace";
import { diagnosisLabels } from "@/lib/lifecycle";
import type { Incident } from "@/types/contracts";

const views = {
  Summary:
    "The finding, affected services and recommended next check require a retained case snapshot.",
  Evidence:
    "Citations will open the original observation for this incident and evidence version.",
  Logs: "Case-scoped log excerpts require a retained log source.",
  Metrics:
    "Observed values, units and collection windows require metric evidence.",
  Traces:
    "Observed calls and the selected trace waterfall require retained spans.",
  Timeline:
    "Timestamped tool activity and case changes require the incident stream.",
};
export function Investigation({
  id,
  incident,
}: {
  id?: string;
  incident?: Incident;
}) {
  const [view, setView] = useState<keyof typeof views>("Summary");
  const [pane, setPane] = useState("Workspace");
  return (
    <>
      <Heading
        title={id ? "Incident investigation" : "Investigations"}
        description={
          id
            ? `Case · ${id}`
            : "Follow agent activity and inspect the evidence behind a finding."
        }
      >
        <button className="control" disabled>
          <ScanLine size={16} /> Start investigation
        </button>
      </Heading>
      <div className="mobile-panes view-tabs" aria-label="Investigation panels">
        {["Activity", "Workspace", "Review"].map((label) => (
          <button
            key={label}
            aria-pressed={pane === label}
            onClick={() => setPane(label)}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="investigation-grid" data-pane={pane}>
        <Panel title="Agent activity" action={<OfflineBadge />}>
          <Blank icon={ListTree} title="Stream offline">
            Recorded investigation steps will appear in time order.
          </Blank>
        </Panel>
        <Panel title="Case workspace">
          <div className="view-tabs" aria-label="Case views">
            {(Object.keys(views) as (keyof typeof views)[]).map((tab) => (
              <button
                key={tab}
                aria-pressed={view === tab}
                onClick={() => setView(tab)}
              >
                {tab}
              </button>
            ))}
          </div>
          {view === "Traces" ? (
            <ObservedTrace />
          ) : (
            <Blank title={`${view} unavailable`}>{views[view]}</Blank>
          )}
        </Panel>
        <Panel title="Finding review">
          <div className="panel-copy">
            <strong>
              {diagnosisLabels(
                incident?.incident_id === id ? incident : undefined,
              ).join(" · ")}
            </strong>
            <p>Review requires a versioned diagnosis and cited evidence.</p>
            <Link
              className="text-link"
              href={
                id
                  ? `/fault-dna?incident=${encodeURIComponent(id)}`
                  : "/fault-dna"
              }
            >
              Inspect Fault DNA <ArrowUpRight size={14} />
            </Link>
            <div className="button-row">
              {["Confirm", "Correct", "Reject"].map((label) => (
                <button className="control" key={label} disabled>
                  {label}
                </button>
              ))}
            </div>
          </div>
        </Panel>
      </div>
    </>
  );
}
