"use client";

import { useState } from "react";
import { IS_MOCK_MODE } from "@/api";
import { buildTopology } from "@/lib/topology.mjs";

export default function ServiceBlastRadius({ incident, onSelectExhibit }) {
  const [focus, setFocus] = useState(incident.service);
  const [traceOnly, setTraceOnly] = useState(false);
  const { nodes, edges, missing, selected, role } = buildTopology(incident, traceOnly);
  const current = nodes.has(focus) ? focus : incident.service;
  const incoming = edges.filter(e => e.callee === current);
  const outgoing = edges.filter(e => e.caller === current);
  const exhibits = [...nodes.get(current)];
  const labels = name => (
    <span className="flex flex-wrap gap-x-2 text-xs font-medium">
      {name === incident.service && <span className="text-critical">Alert source</span>}
      {name === selected && <span className="text-review">{role}</span>}
    </span>
  );

  function lane(title, items, prop) {
    return (
      <div className="flex flex-col gap-2 min-w-0">
        <h3 className="text-xs text-muted">{title} · {items.length}</h3>
        {!items.length && <p className="border border-dashed border-edge rounded-xl p-3 text-xs text-subtle">No recorded calls</p>}
        {items.map(edge => (
          <button type="button" key={edge[prop]} onClick={() => setFocus(edge[prop])}
            className="text-left space-y-1 rounded-xl bg-surface border border-edge p-3 hover:border-ice hover:bg-raised transition-colors">
            <span className="block font-mono text-sm">{edge[prop]}</span>
            {labels(edge[prop])}
            <span className="block text-xs text-muted">
              {edge.trace && <span className="text-ice">Case trace</span>}
              {edge.graph && (edge.trace ? " + 24h graph" : "24h graph")}
            </span>
          </button>
        ))}
      </div>
    );
  }

  const arrow = count => <span aria-hidden="true" className="text-ice text-xl text-center">{count > 0 && <><span className="lg:hidden">↓</span><span className="hidden lg:inline">→</span></>}</span>;
  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-4 [overflow-wrap:anywhere]" aria-label="Service dependencies">
      <header className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="font-semibold">Service dependencies</h2>
          <p className="text-xs text-muted mt-1">{IS_MOCK_MODE ? "Sample telemetry" : "Jaeger"} · Arrows show call direction. A call alone cannot establish fault propagation.</p>
        </div>
        <div className="flex gap-1.5">
          {["All calls", "Case traces"].map((label, index) => (
            <button key={label} type="button" aria-pressed={traceOnly === Boolean(index)} onClick={() => setTraceOnly(Boolean(index))}
              className="ex-btn px-3 min-h-10 rounded-lg text-xs aria-pressed:bg-accent/15 aria-pressed:border-accent aria-pressed:text-ice">{label}</button>
          ))}
        </div>
      </header>
      {missing.length > 0 && <p role="status" className="text-warning text-sm">{missing.join(" and ")} unavailable. The map may be incomplete.</p>}
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <label className="flex items-center gap-2 max-w-full min-w-0">
          <span className="text-muted shrink-0">Focus</span>
          <select value={current} onChange={e => setFocus(e.target.value)} className="ex-well min-w-0 max-w-full rounded-lg p-2 text-sm">
            {[...nodes.keys()].map(name => <option key={name}>{name}</option>)}
          </select>
        </label>
        {current !== incident.service && <button className="text-ice py-2" onClick={() => setFocus(incident.service)}>Return to alert</button>}
        <span className="ml-auto text-muted">{edges.length} directed {edges.length === 1 ? "link" : "links"} in view</span>
      </div>
      <div className="ex-well rounded-xl p-3 sm:p-4">
        <div className="grid gap-3 items-center lg:grid-cols-[1fr_auto_1fr_auto_1fr]">
          {lane("Callers", incoming, "caller")}
          {arrow(incoming.length)}
          <div aria-live="polite" className="min-w-0 rounded-xl bg-accent/10 border border-accent/60 p-4 space-y-2">
            <p className="font-mono text-xs text-ice uppercase tracking-wider">Selected service</p>
            <p className="font-semibold">{current}</p>
            {labels(current)}
            <p className="text-xs text-muted">{incoming.length} incoming · {outgoing.length} outgoing</p>
          </div>
          {arrow(outgoing.length)}
          {lane("Dependencies", outgoing, "callee")}
        </div>
        {!edges.length && <p className="mt-4 text-sm text-muted">{incident.status === "investigating" ? "Waiting for dependency evidence…" :
          "No structured links recorded for this view. Service names alone cannot establish a call."}</p>}
      </div>
      <div className="flex flex-wrap gap-2 items-center text-xs">
        <span className="text-muted">Related evidence · {exhibits.length}</span>
        {exhibits.map(id => <button type="button" key={id} className="ex-btn rounded-lg text-ice px-3 min-h-10 font-mono"
          onClick={() => onSelectExhibit(id)}>{id}</button>)}
      </div>
    </section>
  );
}
