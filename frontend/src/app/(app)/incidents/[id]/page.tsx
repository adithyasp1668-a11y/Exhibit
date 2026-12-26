import { Suspense } from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { ServiceGraph } from "@/components/graph/service-graph";
import { StatusPill } from "@/components/shared/status-pill";
import { shortId } from "@/lib/format";

async function IncidentWorkspaceContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <div className="flex flex-col gap-4">
      {/* Incident header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3">
        <div className="flex min-w-0 items-center gap-3">
          <Badge variant="outline" className="font-mono text-xs">
            case: {shortId(id, 12)}
          </Badge>
          <h1 className="truncate text-sm font-semibold">
            Incident investigation workspace
          </h1>
          <StatusPill state="unknown" labelOverride="Not loaded" />
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="font-mono">evidence v—</span>
          <Separator orientation="vertical" className="h-4" />
          <span className="font-mono">case v—</span>
        </div>
      </div>

      {/* Three-pane desktop layout; stacks cleanly on narrow screens (§04, Blueprint §9) */}
      <div className="grid gap-4 xl:grid-cols-[260px_minmax(0,1fr)_320px]">
        {/* Left pane: Live investigation steps & traces */}
        <Card>
          <CardHeader>
            <CardTitle>Investigation Steps</CardTitle>
            <CardDescription>
              Timestamped SSE tool calls and trace selection.
            </CardDescription>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Waiting for <code className="font-mono">GET /api/v1/incidents/&#123;id&#125;/events</code>.
          </CardContent>
        </Card>

        {/* Center pane: Observed service graph & evidence tabs */}
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Observed Service Graph</CardTitle>
              <CardDescription>
                Arrows follow observed caller-to-callee RPC spans. Unreviewed origins are labeled suspected.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ServiceGraph nodes={[]} edges={[]} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Evidence &amp; Trace Waterfall</CardTitle>
              <CardDescription>
                Retained citations from Prometheus, Loki, Jaeger, Kubernetes, and the order journal.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              No evidence records loaded for this case yet.
            </CardContent>
          </Card>
        </div>

        {/* Right pane: Fault DNA & human review controls */}
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Fault DNA</CardTitle>
              <CardDescription>
                Candidate hypotheses, discriminating matrix, contradictions, missing checks, and sensitivity challenge.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-xs text-muted-foreground">
              <p>No finding available. Run investigation once M2 + M3 are connected.</p>
              <Button variant="outline" size="sm" disabled>
                Challenge Diagnosis
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Human Review</CardTitle>
              <CardDescription>
                Diagnosis review is separate from action approval. Every decision requires a reason.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" disabled>
                Confirm
              </Button>
              <Button variant="outline" size="sm" disabled>
                Correct
              </Button>
              <Button variant="destructive" size="sm" disabled>
                Reject
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

export default function IncidentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div className="rounded-lg border border-border bg-card p-6 text-xs text-muted-foreground">
          Loading incident workspace…
        </div>
      }
    >
      <IncidentWorkspaceContent params={params} />
    </Suspense>
  );
}
