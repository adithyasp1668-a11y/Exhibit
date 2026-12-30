import type { TraceResponse } from "../types/contracts";

export function traceGraph(trace: TraceResponse) {
  const spans = trace.spans.filter((span) => span.trace_id === trace.trace_id);
  const byId = new Map(spans.map((span) => [span.span_id, span]));
  const services = [...new Set(spans.map((span) => span.service))];
  let partial = trace.partial || spans.length !== trace.spans.length;
  const edges = spans.flatMap((span) => {
    if (!span.parent_span_id) return [];
    const parent = byId.get(span.parent_span_id);
    if (!parent) {
      partial = true;
      return [];
    }
    if (parent.service === span.service) return [];
    const correlatedErrors =
      parent.status === "error" && span.status === "error";
    return [
      {
        id: span.span_id,
        source: parent.service,
        target: span.service,
        label: correlatedErrors ? "Errors at both ends" : span.operation,
        ariaLabel: [parent.service, "calls", span.service, span.operation].join(
          " ",
        ),
        style: correlatedErrors ? { stroke: "var(--destructive)" } : undefined,
      },
    ];
  });
  const nodes = services.map((service, index) => ({
    id: service,
    data: { label: service },
    position: { x: (index % 3) * 240, y: Math.floor(index / 3) * 150 },
  }));
  return { nodes, edges, partial };
}
