import { Search, Shield } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { StatusPill } from "@/components/shared/status-pill";

export function TopBar() {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-border bg-background/80 px-5 backdrop-blur">
      <div className="flex min-w-0 items-center gap-3">
        <Badge variant="outline" className="font-mono text-[11px]">
          exibit-lab / boutique
        </Badge>
        <div className="hidden items-center gap-2 rounded-md border border-border bg-card px-2.5 py-1.5 text-xs text-muted-foreground sm:flex sm:w-64">
          <Search className="size-3.5 shrink-0" aria-hidden="true" />
          <span>Search incidents, traces, orders…</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <StatusPill state="unknown" labelOverride="API: not connected" />
        <div className="flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs text-muted-foreground">
          <Shield className="size-3.5" aria-hidden="true" />
          <span>Viewer</span>
        </div>
      </div>
    </header>
  );
}
