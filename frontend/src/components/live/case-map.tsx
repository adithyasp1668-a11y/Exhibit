"use client";
import dynamic from "next/dynamic";
import { useMemo, type ReactNode } from "react";
import { layoutServices } from "@/lib/live/cases";
import type { Edge } from "@/lib/live/types";
import type { MapEdge } from "@/lib/live/service-map";

const ServiceGraph = dynamic(
  () =>
    import("@/components/graph/service-graph").then(
      (module) => module.ServiceGraph,
    ),
  { loading: () => <p className="quiet-note">Drawing the map…</p> },
);

export type Mark = "alert" | "cause" | "bad" | "good";
const ROOMY = { x: 330, y: 168 };
/** Which service calls which, drawn from what an investigation really saw. */
export function CaseMap({
  edges,
  extra = [],
  marks = {},
  onSelect,
  describe,
  picked = "",
}: {
  edges: (Edge | MapEdge)[];
  extra?: string[];
  marks?: Record<string, Mark | undefined>;
  onSelect?: (service: string) => void;
  /** Fills each box with more than the name, and gives the map room for it. */
  describe?: (service: string) => ReactNode;
  /** Its connections stand out and the rest fades. */
  picked?: string;
}) {
  const near = useMemo(
    () =>
      picked
        ? new Set([
            picked,
            ...edges
              .filter((e) => e.caller === picked || e.callee === picked)
              .flatMap((e) => [e.caller, e.callee]),
          ])
        : null,
    [edges, picked],
  );
  const nodes = useMemo(() => {
    const names = [
      ...new Set([...edges.flatMap((e) => [e.caller, e.callee]), ...extra]),
    ];
    return layoutServices(names, edges, describe && ROOMY).map(({ name, x, y }) => ({
      id: name,
      position: { x, y },
      data: { label: describe ? describe(name) : name },
      className: [
        "map-node",
        describe && "map-detail",
        Object.hasOwn(marks, name) && marks[name] && `map-${marks[name]}`,
        name === picked && "map-picked",
        near && !near.has(name) && "map-faded",
      ]
        .filter(Boolean)
        .join(" "),
      sourcePosition: "right" as never,
      targetPosition: "left" as never,
    }));
  }, [edges, extra, marks, describe, picked, near]);
  const lines = useMemo(() => {
    const failing = (name: string) => marks[name] === "cause" || marks[name] === "bad";
    const spreads = (caller: string, callee: string) =>
      failing(callee) && (failing(caller) || marks[caller] === "alert");
    return edges.map((edge) => {
        const { caller, callee } = edge;
        const origin = "origin" in edge ? edge.origin : "observed";
        return {
          id: `${caller}>${callee}`,
          source: caller,
          target: callee,
          ariaLabel: `${caller} calls ${callee} · ${origin}`,
          type: "smoothstep",
          style: origin === "declared" ? { strokeDasharray: "6 5" } : undefined,
          markerEnd: {
            type: "arrowclosed" as never,
            color:
              marks[callee] === "cause" || marks[callee] === "bad"
                ? "#ff3b00"
                : "#8b8375",
          },
          // Trouble moves along these lines, from the failing service to the ones that call it.
          animated: spreads(caller, callee) ||
            (origin !== "declared" && Boolean(picked) && (caller === picked || callee === picked)),
          className: [
            (marks[callee] === "cause" || marks[callee] === "bad") &&
              "map-line-bad",
            spreads(caller, callee) && "map-line-spread",
            picked && caller !== picked && callee !== picked && "map-faded",
          ]
            .filter(Boolean)
            .join(" "),
        };
      });
    }, [edges, marks, picked]);
  return (
    <div className="case-map">
      <ServiceGraph nodes={nodes} edges={lines} tall={Boolean(describe)} onSelectService={onSelect} />
    </div>
  );
}
