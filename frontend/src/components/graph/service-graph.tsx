"use client";

import "@xyflow/react/dist/style.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
  type OnNodesChange,
  type ReactFlowInstance,
} from "@xyflow/react";
import { Badge } from "@/components/ui/badge";

export interface ServiceGraphProps {
  nodes: Node[];
  edges: Edge[];
  partial?: boolean;
  /** Room for nodes that hold a description. */
  tall?: boolean;
  onSelectService?: (serviceId: string) => void;
}

/**
 * Interactive React Flow service dependency & fault propagation canvas (§04, Blueprint §8).
 * Only renders observed nodes/edges supplied by M2 /api/v1/traces or /api/v1/services.
 */
export function ServiceGraph({
  nodes,
  edges,
  partial = false,
  tall = false,
  onSelectService,
}: ServiceGraphProps) {
  const box = useRef<HTMLDivElement>(null);
  const flow = useRef<ReactFlowInstance | null>(null);
  // React Flow hides a node it has no size for, so sizes must outlive a redraw.
  const [sizes, setSizes] = useState<Record<string, Node["measured"]>>({});
  const measure = useCallback<OnNodesChange>((changes) => {
    const found = changes.getByType("dimensions").flatMap((change) =>
      change.dimensions
        ? [[change.id, change.dimensions] as const]
        : [],
    );
    if (found.length)
      setSizes((old) => ({ ...old, ...Object.fromEntries(found) }));
  }, []);
  const sized = useMemo<Node[]>(
    () => nodes.map((node) => ({ ...node, measured: sizes[node.id] })),
    [nodes, sizes],
  );
  const empty = nodes.length === 0;
  // Full screen and window changes would otherwise leave the map at its old size.
  useEffect(() => {
    if (!box.current) return;
    const watch = new ResizeObserver(() => {
      requestAnimationFrame(() => flow.current?.fitView());
    });
    watch.observe(box.current);
    return () => watch.disconnect();
  }, [empty]);
  if (empty) {
    return (
      <div className="flex h-[380px] flex-col items-center justify-center rounded-lg border border-dashed border-border bg-card/40 text-center">
        <p className="text-sm font-medium">No observed service spans loaded</p>
        <p className="mt-1 max-w-sm text-xs text-muted-foreground">
          Connect to M2 <code className="font-mono">/api/v1/traces/&#123;id&#125;</code> or{" "}
          <code className="font-mono">/api/v1/services</code> to plot observed caller-to-callee edges.
        </p>
      </div>
    );
  }

  return (
    <div
      ref={box}
      className={`relative ${tall ? "h-[max(480px,72svh)]" : "h-[420px]"} w-full overflow-hidden rounded-lg border border-border bg-background`}
      onKeyDown={(event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        const id = (event.target as HTMLElement)
          .closest(".react-flow__node")
          ?.getAttribute("data-id");
        if (!id || !onSelectService) return;
        event.preventDefault();
        onSelectService(id);
      }}
    >
      {partial ? (
        <div className="pointer-events-none absolute top-3 left-3 z-10">
          <Badge variant="warning">Partial trace</Badge>
        </div>
      ) : null}
      <ReactFlow
        nodes={sized}
        onNodesChange={measure}
        edges={edges}
        fitView
        onInit={(instance) => {
          flow.current = instance;
        }}
        minZoom={0.3}
        onNodeClick={(_, node) => onSelectService?.(node.id)}
      >
        <Background gap={20} size={1} color="var(--border)" />
        <Controls />
        <MiniMap pannable zoomable />
      </ReactFlow>
    </div>
  );
}
