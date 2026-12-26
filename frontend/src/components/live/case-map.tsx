"use client";
import dynamic from "next/dynamic";
import { useMemo } from "react";
import { layoutServices } from "@/lib/live/cases";
import type { Edge } from "@/lib/live/types";

const ServiceGraph = dynamic(
  () =>
    import("@/components/graph/service-graph").then(
      (module) => module.ServiceGraph,
    ),
  { loading: () => <p className="quiet-note">Drawing the map…</p> },
);

export type Mark = "alert" | "cause" | "bad" | "good";
/** Which service calls which, drawn from what an investigation really saw. */
export function CaseMap({
  edges,
  extra = [],
  marks = {},
  onSelect,
}: {
  edges: Edge[];
  extra?: string[];
  marks?: Record<string, Mark | undefined>;
  onSelect?: (service: string) => void;
}) {
  const nodes = useMemo(() => {
    const names = [
      ...new Set([...edges.flatMap((e) => [e.caller, e.callee]), ...extra]),
    ];
    return layoutServices(names, edges).map(({ name, x, y }) => ({
      id: name,
      position: { x, y },
      data: { label: name },
      className: `map-node ${marks[name] ? `map-${marks[name]}` : ""}`,
      sourcePosition: "right" as never,
      targetPosition: "left" as never,
    }));
  }, [edges, extra, marks]);
  const lines = useMemo(
    () =>
      edges.map(({ caller, callee }) => ({
        id: `${caller}>${callee}`,
        source: caller,
        target: callee,
        ariaLabel: `${caller} calls ${callee}`,
        markerEnd: {
          type: "arrowclosed" as never,
          color:
            marks[callee] === "cause" || marks[callee] === "bad"
              ? "#ff3b00"
              : "#8b8375",
        },
        className:
          marks[callee] === "cause" || marks[callee] === "bad"
            ? "map-line-bad"
            : undefined,
      })),
    [edges, marks],
  );
  return (
    <div className="case-map">
      <ServiceGraph nodes={nodes} edges={lines} onSelectService={onSelect} />
    </div>
  );
}
