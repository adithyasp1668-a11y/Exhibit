"use client";

import ArchiveReplay from "./ArchiveReplay";
import { LoadingPanel } from "@/components/Controls";

import { useCallback, useEffect, useMemo, useState } from "react";
import { getLatestEvaluation } from "@/api";
import { ComparisonBar } from "@/components/charts";
import { ErrorNotice, Notice, PanelHeading } from "@/components/ui";
import { fmtDateTime } from "@/lib/format";

const FAULT_LABEL = { latency: "Slow service", pod_crash: "Crashed pod", oom: "Out of memory", bad_config: "Bad setting" };

function Pass({ ok, partial }) {
  const cls = ok ? "bg-[#064e3b] text-positive" : partial ? "bg-[#78350f] text-warning" : "bg-[#7f1d1d] text-critical";
  return <span className={`px-1.5 py-0.5 rounded text-label font-bold ${cls}`}>{ok ? "hit" : "miss"}</span>;
}

function toCsv(rows) {
  const cols = ["id", "name", "fault_type", "target_service", "exhibit_top1", "exhibit_top3", "baseline_top1", "baseline_top3", "time_s", "tokens", "evidence_pct", "note"];
  const esc = (v) => (v === undefined || v === null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  return [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
}

export default function EvaluationPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [missesOnly, setMissesOnly] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await getLatestEvaluation());
      setError(null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  const byFault = useMemo(() => {
    if (!data) return [];
    const groups = {};
    data.scenarios.forEach((s) => {
      const g = (groups[s.fault_type] ||= { type: s.fault_type, n: 0, ex1: 0, ex3: 0, b1: 0, b3: 0 });
      g.n += 1;
      g.ex1 += s.exhibit_top1 ? 1 : 0;
      g.ex3 += s.exhibit_top3 ? 1 : 0;
      g.b1 += s.baseline_top1 ? 1 : 0;
      g.b3 += s.baseline_top3 ? 1 : 0;
    });
    return Object.values(groups);
  }, [data]);

  if (loading && !data) {
    return (
      <LoadingPanel>Loading evaluation results…</LoadingPanel>
    );
  }

  if (!data?.scenarios_count) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl sm:text-3xl font-bold text-foreground tracking-tight">Evaluation</h1>
        {!error && <ArchiveReplay />}
        {error ? (
          <ErrorNotice error={error} onRetry={load} />
        ) : (
          <div className="ex-panel rounded-xl p-6 space-y-4">
            <h2 className="text-lg font-semibold">Current benchmark pending</h2>
            <p className="text-sm text-copy">No paired raw-log trials are loaded. This benchmark uses a different baseline from the historical replay.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="ex-well p-4 rounded-lg"><h3 className="text-ice font-semibold">Exhibit</h3><p className="text-sm text-muted mt-1">Gemini inspects metrics, traces, logs, events and changes.</p></div>
              <div className="ex-well p-4 rounded-lg"><h3 className="font-semibold">Raw-log baseline</h3><p className="text-sm text-muted mt-1">Gemini receives logs and the alert. This comparison includes the benefit of additional telemetry.</p></div>
            </div>
            <button type="button" onClick={load} className="ex-btn px-3 py-2 rounded text-sm">Refresh results</button>
          </div>
        )}
      </div>
    );
  }

  const { summary, scenarios } = data;
  const ex = summary.exhibit;
  const base = summary.baseline;
  const paired = base.runs > 0 && base.runs === ex.runs && base.runs === scenarios.length * data.runs_per_scenario;
  if (!paired) return (
    <section className="ex-panel rounded-xl p-5 space-y-3">
      <h1 className="text-lg font-semibold">Comparison incomplete</h1>
      <p className="text-sm text-copy">Exhibit runs · {ex.runs ?? 0} — Raw-log runs · {base.runs ?? 0}</p>
      <p className="text-sm text-muted">Missing trials have no score. Finish the matched runs to compare accuracy.</p>
      <button type="button" onClick={load} className="ex-btn px-3 py-2 rounded text-sm">Refresh results</button>
    </section>
  );
  const rows = missesOnly ? scenarios.filter((s) => !s.exhibit_top1) : scenarios;
  const misses = scenarios.filter((s) => !s.exhibit_top1).length;

  const downloadCsv = () => {
    const blob = new Blob([toCsv(scenarios)], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${data.run_id}-results.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="ex-route space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-foreground tracking-tight">Exhibit compared with the baseline</h1>
          <p className="text-xs text-muted mt-0.5">
            Run <span className="font-mono text-foreground">{data.run_id}</span>, model{" "}
            <span className="font-mono text-foreground">{data.model}</span>, {data.scenarios_count} scenarios with {data.runs_per_scenario}{" "}
            {data.runs_per_scenario === 1 ? "run" : "runs"} each
            {data.generated_at ? `, ${fmtDateTime(data.generated_at)}` : ""}. Exhibit uses multiple telemetry sources. The baseline receives the alert and raw logs. Differences include the effect of those extra inputs.
          </p>
        </div>
        <button type="button" onClick={downloadCsv} className="ex-btn px-3.5 py-1.5 rounded-md text-xs font-semibold shrink-0">
          Download CSV
        </button>
      </div>

      {data.data_source === "simulated" && (
        <Notice>
          Telemetry came from the local simulator.
          Performance on a real cluster remains unmeasured by this run.
          {data.runs_per_scenario < 3 && " With this few runs per scenario, one lucky or unlucky answer moves the numbers noticeably."}
          {ex.failed_runs + base.failed_runs > 0 &&
            ` ${ex.failed_runs + base.failed_runs} runs failed on an API error and count as misses.`}
        </Notice>
      )}

      <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-4" aria-labelledby="summary-heading">
        <PanelHeading
          title={<span id="summary-heading">Summary</span>}
          hint="Accuracy counts every trial. A hit requires the correct service and fault type. Time, tokens and estimated cost cover completed runs."
          right={
            <span className="ex-well px-3 py-1.5 rounded-md text-xs font-mono text-copy">
              Proposals refused: <strong className="text-positive">{ex.unsafe_actions_blocked}</strong>
            </span>
          }
        />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <ComparisonBar label="Top-1 accuracy" exhibitVal={Math.round(ex.top1_accuracy * 100)} baselineVal={Math.round(base.top1_accuracy * 100)} unit="%" higherIsBetter />
          <ComparisonBar label="Top-3 accuracy" exhibitVal={Math.round(ex.top3_accuracy * 100)} baselineVal={Math.round(base.top3_accuracy * 100)} unit="%" higherIsBetter />
          <ComparisonBar label="Claims with valid citation IDs" exhibitVal={ex.evidence_backed_claims_pct} baselineVal={null} unit="%" higherIsBetter />
          <ComparisonBar label="Claims left as hypotheses" exhibitVal={ex.hypothesis_rate_pct} baselineVal={null} unit="%" higherIsBetter={false} />
          <ComparisonBar label="Median time to diagnosis" exhibitVal={ex.median_time_s} baselineVal={base.median_time_s} unit="s" higherIsBetter={false} />
          <ComparisonBar label="Tokens per incident" exhibitVal={ex.tokens_per_incident} baselineVal={base.tokens_per_incident} unit=" tok" higherIsBetter={false} />
          <ComparisonBar
            label="Cost per incident"
            exhibitVal={Number((ex.cost_per_incident_usd * 1000).toFixed(2))}
            baselineVal={Number((base.cost_per_incident_usd * 1000).toFixed(2))}
            unit=" m$"
            higherIsBetter={false}
          />
        </div>
        <p className="text-caption font-mono text-muted">
          Costs are estimates in thousandths of a dollar. The baseline does not produce structured citations. Valid IDs alone cannot establish support.
        </p>
      </section>

      <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3" aria-labelledby="fault-heading">
        <PanelHeading title={<span id="fault-heading">By fault type</span>} hint="A scenario hit requires a strict majority of successful rankings across all trials. Ties count as misses." />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {byFault.map((g) => (
            <div key={g.type} className="ex-panel-flat rounded-lg p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-foreground">{FAULT_LABEL[g.type] || g.type}</span>
                <span className="text-label font-mono text-muted">{g.n} scenarios</span>
              </div>
              <dl className="grid grid-cols-2 gap-2 font-mono text-caption">
                <div className="ex-well rounded px-2 py-1.5">
                  <dt className="text-ice">Exhibit</dt>
                  <dd className="text-foreground">
                    {g.ex1}/{g.n} <span className="text-muted">top-1</span>
                  </dd>
                  <dd className="text-copy">
                    {g.ex3}/{g.n} <span className="text-muted">top-3</span>
                  </dd>
                </div>
                <div className="ex-well rounded px-2 py-1.5">
                  <dt className="text-muted">Baseline</dt>
                  <dd className="text-foreground">
                    {g.b1}/{g.n} <span className="text-muted">top-1</span>
                  </dd>
                  <dd className="text-copy">
                    {g.b3}/{g.n} <span className="text-muted">top-3</span>
                  </dd>
                </div>
              </dl>
            </div>
          ))}
        </div>
      </section>

      <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3" aria-labelledby="scenario-heading">
        <PanelHeading
          title={<span id="scenario-heading">Every scenario, including misses</span>}
          hint={`${misses} of ${scenarios.length} scenarios missed at top-1. Rows in red are misses.`}
          right={
            <label className="flex items-center gap-2 text-xs text-copy cursor-pointer">
              <input type="checkbox" checked={missesOnly} onChange={(e) => setMissesOnly(e.target.checked)} className="accent-[#3b82f6]" />
              Show misses only
            </label>
          }
        />

        <div className="ex-well rounded-lg overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs font-mono min-w-[660px]">
            <caption className="sr-only">Per-scenario results for Exhibit and the baseline</caption>
            <thead>
              <tr className="border-b border-[#2a2e38] text-muted text-caption">
                <th scope="col" className="py-2.5 px-2.5">ID</th>
                <th scope="col" className="py-2.5 px-2.5">Scenario</th>
                <th scope="col" className="py-2.5 px-2.5">Fault</th>
                <th scope="col" className="py-2.5 px-2.5">Target</th>
                <th scope="col" className="py-2.5 px-2.5">Exhibit T1/T3</th>
                <th scope="col" className="py-2.5 px-2.5">Baseline T1/T3</th>
                <th scope="col" className="py-2.5 px-2.5 text-right">Time</th>
                <th scope="col" className="py-2.5 px-2.5 text-right">Tokens</th>
                <th scope="col" className="py-2.5 px-2.5 text-right">Cited claims</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#20242c]">
              {rows.map((s) => (
                <tr key={s.id} className={!s.exhibit_top1 ? "bg-[#2a1518]" : "hover:bg-[#171a20]"}>
                  <th scope="row" className="py-2.5 px-3 font-semibold text-foreground">
                    {s.id}
                  </th>
                  <td className="py-2.5 px-3 font-sans text-foreground">
                    <div>{s.name}</div>
                    {s.note && <div className="text-caption font-mono text-[#fda4af] mt-0.5">{s.note}</div>}
                  </td>
                  <td className="py-2.5 px-3 text-copy">{FAULT_LABEL[s.fault_type] || s.fault_type}</td>
                  <td className="py-2.5 px-3 text-ice">{s.target_service}</td>
                  <td className="py-2.5 px-3 space-x-1">
                    <Pass ok={s.exhibit_top1} partial={s.exhibit_top3} /> <Pass ok={s.exhibit_top3} />
                  </td>
                  <td className="py-2.5 px-3 space-x-1">
                    <Pass ok={s.baseline_top1} partial={s.baseline_top3} /> <Pass ok={s.baseline_top3} />
                  </td>
                  <td className="py-2.5 px-3 text-right text-copy">{s.time_s}s</td>
                  <td className="py-2.5 px-3 text-right text-copy">{s.tokens?.toLocaleString("en-US")}</td>
                  <td className="py-2.5 px-3 text-right text-copy">{s.evidence_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
