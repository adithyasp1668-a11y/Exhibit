import { Activity, CreditCard, PlugZap } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ExposureChart } from "@/components/charts/exposure-chart";
import { StatusPill } from "@/components/shared/status-pill";
import { EmptyState } from "@/components/shared/empty-state";

export default function OverviewPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Overview</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Environment health, telemetry freshness, active incidents, and open transaction exposure by currency.
          </p>
        </div>
        <StatusPill state="unknown" labelOverride="Awaiting M2 /api/v1" />
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardDescription>Open Incidents</CardDescription>
            <CardTitle className="text-2xl font-mono">—</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Populated from <code className="font-mono">GET /api/v1/incidents</code>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardDescription>Open Exposure (per currency)</CardDescription>
            <CardTitle className="text-2xl font-mono">—</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Currencies are never summed together.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardDescription>Telemetry Sources</CardDescription>
            <CardTitle className="text-2xl font-mono">— / 5</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Prometheus · Loki · Jaeger · Kubernetes · Journal
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CreditCard className="size-4 text-muted-foreground" aria-hidden="true" />
              Exposure Breakdown
            </CardTitle>
            <CardDescription>
              Incomplete, manual-review, and retry-eligible counts per currency.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ExposureChart data={[]} />
          </CardContent>
        </Card>

        <EmptyState
          icon={PlugZap}
          title="No live telemetry connected"
          description="Start M4's lab and M2's FastAPI server on port 8000 to view real source freshness, alerts, and open incidents. Exibit never displays fabricated uptime or scores."
        />
      </div>

      <EmptyState
        icon={Activity}
        title="Incident inbox is empty"
        description="Submit a manual alert or wait for an authenticated Alertmanager webhook delivery to create an incident case."
      />
    </div>
  );
}
