import archive from "@/lib/archiveReplay.json";

export default function ArchiveReplay() {
  const rows = archive.rows;
  const hits = key => rows.filter(row => row[key].top1).length;
  const skipped = rows.filter(row => !row.rule.ranked).length;
  return (
    <section className="ex-panel rounded-xl p-4 sm:p-6 space-y-4" aria-labelledby="archive-heading">
      <p className="text-xs font-mono text-ice">Historical replay · 12 Dec 2026 · Simulation</p>
      <h2 id="archive-heading" className="text-lg font-semibold">Which service failed, and why?</h2>
      <p className="text-sm text-copy">One archived investigation per scenario. A hit requires the first diagnosis to match both the service and the fault type.</p>
      <div className="grid gap-2 grid-cols-2">
        {["exhibit", "rule"].map(key => (
          <div key={key} className="ex-well rounded-lg min-w-0 p-2.5 sm:p-4">
            <h3 className="text-xs sm:text-sm font-semibold min-h-9 sm:min-h-0">{key === "exhibit" ? "Archived Exhibit" : "First anomalous metric"}</h3>
            <p className="text-xl sm:text-3xl font-mono text-foreground my-1">{hits(key)}/{rows.length} <span className="text-xs">correct</span></p>
            <div aria-hidden="true" className="my-3 flex gap-0.5 sm:gap-1">
              {rows.map(row => <span key={row.id} className={`h-2 flex-1 rounded-sm ${row[key].top1 ? "bg-ice" : row[key].ranked ? "bg-warning" : "bg-line"}`} />)}
            </div>
            <p className="text-xs sm:text-sm text-muted">{key === "exhibit" ? "Recorded Gemini diagnoses" : rows.length - hits(key) - skipped + " incorrect · " + skipped + " unanswered"}</p>
          </div>
        ))}
      </div>
      <p className="text-sm text-copy">The rule scans metrics Exhibit chose to fetch. It recognizes latency, restarts, memory and CPU, so it cannot diagnose configuration faults. This replay measures ranking on saved evidence. Current accuracy and engineer time savings remain unmeasured.</p>
      <details>
        <summary className="cursor-pointer text-sm font-semibold text-ice py-2">Inspect all scenarios</summary>
        <ul className="mt-3 space-y-2">
          {rows.map(row => (
            <li key={row.id} className="ex-well p-3 rounded-lg text-sm break-words">
              <h3 className="font-semibold">{row.id} · {row.name}</h3>
              <p className="text-muted">Expected {row.expected.replace(":", " / ")}</p>
              {["exhibit", "rule"].map(key => (
                <p key={key} className={row[key].top1 ? "text-copy" : "text-amber-300"}>
                  {key === "rule" ? "Rule" : "Exhibit"} · {row[key].ranked ? (row[key].top1 ? "Hit" : "Miss") + " · " + row[key].ranked.split(" > ")[0].replace(":", " / ") : "No answer"}
                </p>
              ))}
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted mt-3">Git {archive.revision} · Run {archive.run} · Reproduce with <code>python -m eval.replay_archive</code></p>
      </details>
      <details className="text-sm text-copy">
        <summary className="cursor-pointer font-semibold text-ice py-2">Separate outage check · S01 missed without traces</summary>
        <p className="mt-2">On 13 Dec, Gemini identified catalog latency with full telemetry (14.7 s). With Jaeger offline it blamed the frontend (9.2 s, 65% confidence). Both attempts used the same simulated incident. See docs/LIVE_CHECK.md.</p>
      </details>
    </section>
  );
}
