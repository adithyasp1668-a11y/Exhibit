"use client";
import { useState } from "react";
import { Clock, Gauge, RadioTower, ShieldCheck } from "lucide-react";
import { LinkBadge, Problem, Waiting } from "@/components/live/bits";
import { useLive, useLoad } from "@/components/live/provider";
import {
  average,
  caseState,
  duration,
  minutesToFix,
  sentence,
} from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import type { Case, Score } from "@/lib/live/types";
import { Blank, Heading, Metrics, Panel } from "./common";

const PERIODS = [7, 30, 90];
const percent = (value: number) => `${Math.round(value * 100)}%`;

function byService(cases: Case[]) {
  const groups = new Map<string, Case[]>();
  for (const item of cases)
    groups.set(item.service, [...(groups.get(item.service) ?? []), item]);
  return [...groups].sort((a, b) => b[1].length - a[1].length);
}

function Benchmark() {
  const { data, error } = useLoad("latest", api.evaluation);
  if (error) return <Problem>{error}</Problem>;
  if (!data) return <p className="quiet-note">Loading…</p>;
  if (!data.scenarios_count)
    return (
      <Blank icon={Gauge} title="No accuracy test yet">
        Run the test on the backend with python eval/evaluate.py. The newest
        result shows up here.
      </Blank>
    );
  const rows: [string, (score: Score) => string][] = [
    ["Right on the first guess", (s) => percent(s.top1_accuracy)],
    ["Right within three guesses", (s) => percent(s.top3_accuracy)],
    ["Usual time", (s) => `${s.median_time_s} s`],
    ["Cost for one incident", (s) => `$${s.cost_per_incident_usd.toFixed(4)}`],
  ];
  return (
    <>
      <p className="quiet-note">
        {data.scenarios_count} known faults, {data.runs_per_scenario} run
        {data.runs_per_scenario === 1 ? "" : "s"} each, using {data.model}.
      </p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Measured</th>
              <th>Exhibit</th>
              <th>AI without evidence tools</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, show]) => (
              <tr key={label}>
                <td>{label}</td>
                <td>
                  <strong>{show(data.summary.exhibit)}</strong>
                </td>
                <td>{show(data.summary.baseline)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Fault</th>
              <th>Service</th>
              <th>Exhibit</th>
              <th>AI without evidence tools</th>
            </tr>
          </thead>
          <tbody>
            {data.scenarios.map((scenario) => (
              <tr key={scenario.id}>
                <td>{scenario.name}</td>
                <td>{scenario.target_service}</td>
                <td>{scenario.exhibit_top1 ? "Found" : "Missed"}</td>
                <td>{scenario.baseline_top1 ? "Found" : "Missed"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function Reports({ evaluation = false }: { evaluation?: boolean }) {
  const { cases } = useLive();
  const [bench, setBench] = useState(evaluation);
  const [days, setDays] = useState(30);
  const [now] = useState(() => Date.now());
  const recent =
    cases?.filter(
      (item) => now - Date.parse(item.firing_time) < days * 86_400_000,
    ) ?? [];
  const reviewed = recent.filter((item) => item.reviews.length);
  const right = reviewed.filter((item) => item.reviews[0].decision === "accept");
  const seconds = average(
    recent.map((item) => item.metrics?.time_to_diagnosis_s),
  );
  return (
    <>
      <Heading
        title="Reports"
        description="How often things break, how fast they get fixed, and how often Exhibit is right."
      >
        <select
          aria-label="Period"
          value={days}
          onChange={(event) => setDays(Number(event.target.value))}
        >
          {PERIODS.map((period) => (
            <option key={period} value={period}>
              Last {period} days
            </option>
          ))}
        </select>
      </Heading>
      <Metrics
        items={[
          {
            label: "Incidents",
            note: `Opened in the last ${days} days`,
            icon: RadioTower,
            value: cases && recent.length,
          },
          {
            label: "Time to a fix",
            note: "Average, from alert to a check that it worked",
            icon: Clock,
            value: cases && duration(average(recent.map(minutesToFix))),
          },
          {
            label: "Time to a cause",
            note: "Average investigation",
            icon: Gauge,
            value:
              seconds === null
                ? null
                : seconds < 1
                  ? "under 1 s"
                  : `${Math.round(seconds)} s`,
          },
          {
            label: "Causes accepted",
            note: `Out of ${reviewed.length} reviewed`,
            icon: ShieldCheck,
            value: reviewed.length
              ? percent(right.length / reviewed.length)
              : null,
          },
        ]}
      />
      <Panel title="Details" action={<LinkBadge />}>
        <div className="view-tabs">
          <button aria-pressed={!bench} onClick={() => setBench(false)}>
            By service
          </button>
          <button aria-pressed={bench} onClick={() => setBench(true)}>
            Accuracy test
          </button>
        </div>
        {bench ? (
          <Benchmark />
        ) : recent.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Incidents</th>
                  <th>Still open</th>
                  <th>Fixed</th>
                  <th>Most serious</th>
                </tr>
              </thead>
              <tbody>
                {byService(recent).map(([service, items]) => (
                  <tr key={service}>
                    <td>{service}</td>
                    <td>{items.length}</td>
                    <td>
                      {items.filter((item) => caseState(item).open).length}
                    </td>
                    <td>
                      {
                        items.filter((item) => caseState(item).key === "fixed")
                          .length
                      }
                    </td>
                    <td>
                      {sentence(
                        ["critical", "high", "warning"].find((level) =>
                          items.some((item) => item.severity === level),
                        ) ?? items[0].severity,
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Waiting title="No incidents in this period">
            Pick a longer period to look further back.
          </Waiting>
        )}
      </Panel>
    </>
  );
}
