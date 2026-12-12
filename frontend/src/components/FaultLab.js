"use client";

import { useCallback, useEffect, useState } from "react";
import { clearFault, getSimulatorState, injectFault, setSourceDown } from "@/api";
import { PanelHeading } from "@/components/ui";
import { fmtClock } from "@/lib/format";

const FAULT_LABEL = { latency: "Slow service", pod_crash: "Crashed pod", oom: "Out of memory", bad_config: "Bad setting" };
const SOURCES = [
  { id: "prometheus", label: "Prometheus" },
  { id: "jaeger", label: "Jaeger" },
  { id: "loki", label: "Loki" },
  { id: "kubernetes", label: "Kubernetes API" },
];

/** Demo controls for the cluster simulator. Shown only when the backend runs against it. */
export default function FaultLab({ onAlert }) {
  const [state, setState] = useState(null);
  const [chosen, setChosen] = useState("S10");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setState(await getSimulatorState());
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    // The fault can also end from elsewhere: approving the right action fixes it.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  const run = async (kind, fn) => {
    setBusy(kind);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  };

  const injected = state?.injected;
  const down = state?.down_sources || [];
  const groups = Object.entries(FAULT_LABEL).map(([type, label]) => ({
    label,
    items: (state?.scenarios || []).filter((s) => s.fault_type === type),
  }));

  return (
    <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-3.5" aria-labelledby="lab-heading">
      <PanelHeading
        title={<span id="lab-heading">Fault lab</span>}
        hint="Break the simulated cluster, then see if Exhibit finds out why. It only sees the alert and the telemetry, never this panel."
        right={
          <span className="skeuo-well px-3 py-1.5 rounded-md text-xs font-mono text-[#cbd2dd] inline-flex items-center gap-2" role="status">
            <span className={`skeuo-led ${injected?.active ? "bg-[#ef4444]" : "bg-[#10b981]"}`} aria-hidden="true" />
            {injected?.active
              ? `${injected.id} active since ${fmtClock(injected.since)} UTC`
              : injected
                ? `Recovered from ${injected.id}`
                : "Cluster healthy"}
          </span>
        }
      />

      <div className="flex flex-col sm:flex-row sm:items-end gap-2.5">
        <div className="flex-1 min-w-0">
          <label htmlFor="lab-scenario" className="block text-[11px] font-mono text-[#98a0ad] mb-1">
            Fault to inject
          </label>
          <select
            id="lab-scenario"
            value={chosen}
            onChange={(e) => setChosen(e.target.value)}
            className="skeuo-well w-full px-3 py-2 rounded text-xs text-[#eceef2] font-mono"
          >
            {groups.map((g) => (
              <optgroup key={g.label} label={g.label}>
                {g.items.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.id} {s.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
        <button
          type="button"
          disabled={Boolean(busy) || !state}
          onClick={() =>
            run("inject", async () => {
              const res = await injectFault(chosen);
              setState(res.state);
              await onAlert?.();
            })
          }
          className="skeuo-btn skeuo-btn-danger px-4 py-2 rounded-md text-xs font-semibold"
        >
          {busy === "inject" ? "Injecting…" : "Inject fault"}
        </button>
        <button
          type="button"
          disabled={Boolean(busy) || !injected?.active}
          onClick={() => run("clear", async () => setState(await clearFault()))}
          className="skeuo-btn px-4 py-2 rounded-md text-xs"
        >
          Clear fault
        </button>
      </div>

      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="text-[11px] font-mono text-[#98a0ad] mb-1.5">Data sources (switch one off to see how missing data is handled)</legend>
        {SOURCES.map((s) => {
          const off = down.includes(s.id);
          return (
            <button
              key={s.id}
              type="button"
              aria-pressed={!off}
              disabled={Boolean(busy) || !state}
              onClick={() => run(s.id, async () => setState(await setSourceDown(s.id, !off)))}
              className="skeuo-btn px-3 py-1.5 rounded-md text-xs"
            >
              <span className={`skeuo-led ${off ? "bg-[#ef4444]" : "bg-[#10b981]"}`} aria-hidden="true" />
              {s.label}
              <span className="font-mono text-[10px] text-[#98a0ad]">{off ? "off" : "on"}</span>
            </button>
          );
        })}
      </fieldset>

      {error && (
        <p role="alert" className="text-xs font-mono text-[#fca5a5]">
          {error}
        </p>
      )}
    </section>
  );
}
