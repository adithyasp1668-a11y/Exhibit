import { Activity, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/shared/empty-state";

export default function IncidentsPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Incidents</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Searchable alert inbox with severity, service, status, and exposure by currency.
          </p>
        </div>
        <Button size="sm" disabled>
          <Plus className="size-4" aria-hidden="true" />
          Manual Alert
        </Button>
      </div>

      <EmptyState
        icon={Activity}
        title="No incidents loaded"
        description="Once connected to M2 GET /api/v1/incidents, filterable incident rows will appear here with keyboard navigation and direct links to the three-pane investigation workspace."
      />
    </div>
  );
}
