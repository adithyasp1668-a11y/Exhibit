"use client";

import "@xyflow/react/dist/style.css";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { Badge } from "@/components/ui/badge";

export interface ServiceGraphProps {
  nodes: Node[];
  edges: Edge[];
  partial?: boolean;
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
  onSelectService,
}: ServiceGraphProps) {
  if (nodes.length === 0) {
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
      className="relative h-[420px] w-full overflow-hidden rounded-lg border border-border bg-background"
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
        nodes={nodes}
        edges={edges}
        fitView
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
