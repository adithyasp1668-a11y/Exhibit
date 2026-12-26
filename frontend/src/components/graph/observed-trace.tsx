"use client";
import dynamic from "next/dynamic";
import { useState } from "react";
import { Network } from "lucide-react";
import type { TraceResponse } from "@/types/contracts";
import { traceGraph } from "@/lib/trace-graph";
import { Blank } from "@/components/workspace/common";

const ServiceGraph = dynamic(() =>
  import("./service-graph").then((module) => module.ServiceGraph),
);

export function ObservedTrace({ trace }: { trace?: TraceResponse }) {
  const [selected, select] = useState("");
  if (!trace?.spans.length)
    return (
      <Blank icon={Network} title="Waiting for observed spans">
        A connected trace supplies service nodes and observed calls. Propagation
        analysis requires correlated error evidence.
      </Blank>
    );
  const graph = traceGraph(trace);
  const spans = trace.spans.filter(
    (span) => span.trace_id === trace.trace_id && span.service === selected,
  );
  return (
    <div>
      <ServiceGraph {...graph} onSelectService={select} />
      <label className="filter-row">
        Inspect service
        <select value={selected} onChange={(e) => select(e.target.value)}>
          <option value="">Choose a service</option>
          {graph.nodes.map((node) => (
            <option key={node.id}>{node.id}</option>
          ))}
        </select>
      </label>
      {spans.map((span) => (
        <p className="panel-copy" key={span.span_id}>
          {span.operation} · {span.duration_ms} ms · {span.status} ·{" "}
          {span.evidence_id}
        </p>
      ))}
    </div>
  );
}
