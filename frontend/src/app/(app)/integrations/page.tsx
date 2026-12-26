import { PlugZap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/shared/empty-state";

export default function IntegrationsPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Integrations</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Connection status and last successful sample time shown separately for Prometheus, Loki, Jaeger, Kubernetes, Alertmanager, and the lab adapter.
          </p>
        </div>
        <Button size="sm" variant="outline" disabled>
          Test Connections
        </Button>
      </div>

      <EmptyState
        icon={PlugZap}
        title="Sources not checked yet"
        description="Next.js proxies /api/v1 requests server-side using API_INTERNAL_URL. No model or cluster credentials ever enter the browser."
      />
    </div>
  );
}
